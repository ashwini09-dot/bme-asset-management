/*
 * complaints.js  -  the Complaints tab
 * ------------------------------------------------------------------
 * A complaint moves through these steps:
 *
 *   open -> assigned -> in progress <-> waiting parts -> closed
 *
 * Buttons on each row depend on the complaint's step and on who you are.
 * (The server checks every action again. Hiding a button is only for
 * convenience.)
 */

async function viewComp(box) {

  /* ---------- 1. The filter boxes and the table area ---------- */

  const statusFilter = sel([
    ['', 'Any status'],
    ['open', 'open'],
    ['assigned', 'assigned'],
    ['in_progress', 'in progress'],
    ['waiting_parts', 'waiting parts'],
    ['closed', 'closed'],
  ]);
  const unassignedBox = h('input', { type: 'checkbox' });
  const mineBox = h('input', { type: 'checkbox' });
  const tableArea = h('div');


  /* ---------- 2. Load the complaints and draw the table ---------- */

  async function loadComplaints() {
    const filters = {
      status: statusFilter.value,
      unassigned: unassignedBox.checked,
      mine: mineBox.checked,
      limit: 200,
    };
    const complaints = await api('/complaints?' + qs(filters));

    function shortProblem(complaint) {
      const text = complaint.problem;
      return text.length > 90 ? text.slice(0, 90) + '...' : text;
    }

    const columns = [
      ['Ticket',    complaint => complaint.ticket_no],
      ['Device',    complaint => complaint.equipment.asset_tag],
      ['Problem',   complaint => shortProblem(complaint), 'wrapt'],
      ['Priority',  complaint => pill(complaint.priority)],
      ['Status',    complaint => pill(complaint.status)],
      ['Raised by', complaint => complaint.raised_by_name || ''],
      ['Actions',   complaint => h('div', { class: 'row' }, buttonsFor(complaint))],
    ];
    tableArea.replaceChildren(table(columns, complaints));
  }


  /* ---------- 3. Which buttons does this person get? ---------- */

  // A small button. If the action fails, the message is shown as a toast.
  function actionButton(text, action) {
    function handleClick() {
      action().catch(problem => toast(problem.message));
    }
    return h('button', { class: 'sm', onclick: handleClick }, text);
  }

  // An action that calls the server, then refreshes the table and the bell.
  function serverAction(method, path, body) {
    return async function () {
      if (body) {
        await send(method, path, body);
      } else {
        await api(path, { method: method });
      }
      loadComplaints();
      refreshBell();
    };
  }

  function buttonsFor(complaint) {
    const buttons = [];
    const id = complaint.id;
    const isMine = (complaint.assigned_to === me.id);
    const isOpen = (complaint.status === 'open');
    const isClosed = (complaint.status === 'closed');

    // Anyone doing repair work can take an unassigned complaint
    if (isOpen && canWork()) {
      buttons.push(actionButton('Take', serverAction('POST', `/complaints/${id}/take`)));
    }

    // Managers can assign (or reassign) until it is closed
    if (canMan() && !isClosed) {
      buttons.push(actionButton('Assign', async () => openAssignForm(complaint)));
    }

    // Work buttons: managers, or the person it is assigned to
    const mayWork = canMan() || isMine;
    if (!isOpen && !isClosed && mayWork) {
      const statusPath = `/complaints/${id}/status`;
      if (complaint.status === 'assigned') {
        buttons.push(actionButton('Start', serverAction('PATCH', statusPath, { status: 'in_progress' })));
      }
      if (complaint.status === 'in_progress') {
        buttons.push(actionButton('Wait parts', serverAction('PATCH', statusPath, { status: 'waiting_parts' })));
      }
      if (complaint.status === 'waiting_parts') {
        buttons.push(actionButton('Resume', serverAction('PATCH', statusPath, { status: 'in_progress' })));
      }
      buttons.push(actionButton('Close', async () => openCloseForm(complaint)));
    }

    return buttons;
  }


  /* ---------- 4. Assign form ---------- */

  async function openAssignForm(complaint) {
    const offDutyBox = h('input', { type: 'checkbox' });
    const peopleDropdown = h('select', {});

    // Fill the dropdown with the people who can be assigned
    async function fillDropdown() {
      const people = await api(`/complaints/${complaint.id}/assignees?` + qs({ include_off_duty: offDutyBox.checked }));

      if (people.length === 0) {
        peopleDropdown.replaceChildren(h('option', { value: '' }, 'Nobody on duty'));
        return;
      }
      const options = people.map(person => {
        const role = person.role.replace('_', ' ');
        const dutyText = person.on_duty ? 'on duty' : 'off duty';
        return h('option', { value: person.id }, `${person.full_name} (${role}) - ${dutyText}`);
      });
      peopleDropdown.replaceChildren(...options);
    }

    await fillDropdown();
    offDutyBox.addEventListener('change', () => fillDropdown().catch(problem => toast(problem.message)));

    // Only the HOD and admin may choose someone who is off duty
    const offDutyOption = HOD.includes(me.role)
      ? h('label', {}, offDutyBox, ' Include people who are off duty')
      : null;

    async function assign() {
      if (!peopleDropdown.value) {
        throw new Error('Choose a person');
      }
      await send('PATCH', `/complaints/${complaint.id}/assign`, { assigned_to: Number(peopleDropdown.value) });
      loadComplaints();
      refreshBell();
    }

    modal('Assign ' + complaint.ticket_no, h('div', {}, fld('Assign to', peopleDropdown), offDutyOption), 'Assign', assign);
  }


  /* ---------- 5. Close form ---------- */

  function openCloseForm(complaint) {
    const causeBox  = h('textarea', { required: true, minlength: 3 });
    const actionBox = h('textarea', { required: true, minlength: 3 });
    const costBox   = h('input', { type: 'number', min: 0, step: '0.01', value: 0 });

    async function closeComplaint() {
      await send('POST', `/complaints/${complaint.id}/close`, {
        root_cause: causeBox.value,
        action_taken: actionBox.value,
        repair_cost: Number(costBox.value) || 0,
      });
      loadComplaints();
      refreshBell();
    }

    const form = h('div', {},
      fld('Root cause', causeBox),
      fld('Action taken', actionBox),
      fld('Repair cost', costBox)
    );
    modal('Close ' + complaint.ticket_no, form, 'Close complaint', closeComplaint);
  }


  /* ---------- 6. Raise a new complaint ---------- */

  async function openRaiseForm() {
    const devices = await api('/equipment?limit=200');

    const deviceDropdown = sel(devices.map(device => [device.id, `${device.asset_tag} - ${device.type.name}`]));
    const priorityDropdown = sel([['low', 'low'], ['medium', 'medium'], ['high', 'high'], ['urgent', 'urgent']], 'medium');
    const problemBox = h('textarea', { required: true, minlength: 5 });

    async function raise() {
      await send('POST', '/complaints', {
        equipment_id: Number(deviceDropdown.value),
        problem: problemBox.value,
        priority: priorityDropdown.value,
      });
      toast('Complaint raised');
      loadComplaints();
    }

    const form = h('div', {},
      fld('Device', deviceDropdown),
      fld('Problem', problemBox),
      fld('Priority', priorityDropdown)
    );
    modal('Raise complaint', form, 'Submit', raise);
  }


  /* ---------- 7. Put everything on the page ---------- */

  const searchButton = h('button', { onclick: () => loadComplaints().catch(problem => toast(problem.message)) }, 'Search');
  const raiseButton  = h('button', { onclick: () => openRaiseForm().catch(problem => toast(problem.message)) }, 'Raise complaint');

  box.append(
    h('div', { class: 'bar' },
      statusFilter,
      h('label', {}, unassignedBox, ' Unassigned'),
      h('label', {}, mineBox, ' Mine'),
      searchButton,
      h('span', { class: 'sp' }),
      raiseButton
    ),
    tableArea
  );

  await loadComplaints();
}
