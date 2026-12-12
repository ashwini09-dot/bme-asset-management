/*
 * equipment.js  -  the Equipment tab
 * ------------------------------------------------------------------
 * Shows the list of devices, with:
 *   - filters (centre, department, status, coverage)
 *   - Details  : everything about one device, plus its history
 *   - Edit     : change a device (admin, HOD, engineers)
 *   - Add      : register a new device (admin, HOD, engineers)
 *
 * The table is drawn from "/overview", a view in the database that
 * already CALCULATES age, % of life used, warranty left, PM due date, etc.
 * Nothing is calculated in this file.
 */

async function viewEquip(box) {

  /* ---------- 1. Filters ---------- */

  // What the person has typed into each filter box
  const filters = { centre: '', department: '', status: '', coverage: '' };

  // A text box that stores what is typed into the "filters" object
  function filterBox(name, placeholder) {
    function remember(event) {
      filters[name] = event.target.value;
    }
    return h('input', { placeholder: placeholder, oninput: remember });
  }

  const tableArea = h('div');


  /* ---------- 2. Load the devices and draw the table ---------- */

  async function loadEquipment() {
    const devices = await api('/overview?' + qs({ ...filters, limit: 200 }));

    function lifeUsed(device) {
      return device.pct_used_life == null ? '' : device.pct_used_life + '%';
    }

    function makeAndModel(device) {
      return [device.make, device.model].filter(Boolean).join(' ');
    }

    // The two buttons at the end of each row
    function rowButtons(device) {
      const detailsButton = h('button', {
        class: 'sm sec',
        onclick: () => showDetails(device).catch(problem => toast(problem.message)),
      }, 'Details');

      const editButton = ADD.includes(me.role)
        ? h('button', {
            class: 'sm',
            onclick: () => openEditForm(device).catch(problem => toast(problem.message)),
          }, 'Edit')
        : null;

      return h('div', { class: 'row' }, detailsButton, editButton);
    }

    const columns = [
      ['Tag',                   device => device.asset_tag],
      ['Centre',                device => device.centre_location],
      ['Department',            device => device.department],
      ['Equipment',             device => device.equipment],
      ['Make / model',          device => makeAndModel(device)],
      ['Age (yrs)',             device => device.equipment_age_years],
      ['Life used',             device => lifeUsed(device)],
      ['Warranty (months left)', device => device.warranty_balance_months],
      ['Coverage',              device => device.maintenance_coverage],
      ['Status',                device => pill(device.status)],
      ['PM due',                device => device.pm_next_due || ''],
      ['Supplier',              device => device.supplier_name || ''],
      ['',                      device => rowButtons(device)],
    ];

    tableArea.replaceChildren(table(columns, devices));
  }


  /* ---------- 3. Details window ---------- */

  async function showDetails(device) {
    // Ask for four things at the same time. If one fails (for example the
    // change history), the others still show. A failed one becomes null.
    const answers = await Promise.allSettled([
      api('/equipment/' + device.id),
      api(`/maintenance?equipment_id=${device.id}&limit=10`),
      api(`/complaints?equipment_id=${device.id}&limit=10`),
      api(`/equipment/${device.id}/history`),
    ]);
    const [full, maintenance, complaints, changes] = answers.map(
      answer => (answer.status === 'fulfilled' ? answer.value : null)
    );
    const extra = full || {};     // PO number, PO date, warranty years live here

    // The facts to show, as [label, value]. Empty ones are hidden below.
    const facts = [
      ['Centre', device.centre_location],
      ['Department', device.department],
      ['Equipment', device.equipment],
      ['Make', device.make],
      ['Model', device.model],
      ['Serial number', device.serial_no],
      ['Supplier', device.supplier_name],
      ['PO number', extra.po_number],
      ['PO date', extra.po_date],
      ['Cost', device.equipment_cost],
      ['Installation date', device.installation_date],
      ['Age (years)', device.equipment_age_years],
      ['Life (years)', device.equipment_life],
      ['Life used', device.pct_used_life == null ? null : device.pct_used_life + '%'],
      ['Replacement due', device.replacement_due_on],
      ['Warranty (years)', extra.warranty_years],
      ['Warranty expiry', device.warranty_expiry],
      ['Warranty months left', device.warranty_balance_months],
      ['Coverage', device.maintenance_coverage],
      ['AMC alert', device.amc_renewal_alert],
      ['PM per year', device.pm_per_year],
      ['PM last done', device.pm_last_done],
      ['PM next due', device.pm_next_due],
      ['Calibration last done', device.cal_last_done],
      ['Calibration next due', device.cal_next_due],
      ['Status', device.status],
      ['Remarks', device.remarks],
    ];

    const shownFacts = facts.filter(fact => fact[1] != null && fact[1] !== '');
    const factRows = shownFacts.map(fact =>
      h('tr', {}, h('th', {}, fact[0]), h('td', { class: 'wrapt' }, String(fact[1])))
    );
    const factsTable = h('div', { class: 'wrap' }, h('table', {}, h('tbody', {}, factRows)));

    // A heading followed by a table (or "None yet")
    function section(title, rows, columns) {
      const body = rows && rows.length ? table(columns, rows) : h('p', { class: 'mut' }, 'None yet');
      return [h('div', { class: 'sec-h' }, title), body];
    }

    const maintenanceSection = section('Maintenance history (last 10)', maintenance, [
      ['Date',   record => record.done_on],
      ['Kind',   record => record.kind],
      ['Result', record => pill(record.result)],
      ['By',     record => record.done_by_name || ''],
    ]);

    const complaintSection = section('Complaints (last 10)', complaints, [
      ['Ticket',  complaint => complaint.ticket_no],
      ['Problem', complaint => complaint.problem.slice(0, 60), 'wrapt'],
      ['Status',  complaint => pill(complaint.status)],
      ['Opened',  complaint => new Date(complaint.opened_at).toLocaleDateString()],
    ]);

    const changeSection = changes
      ? section('Change history', changes, [
          ['When',    change => new Date(change.created_at).toLocaleString()],
          ['By',      change => change.user_name || ''],
          ['Changed', change => Object.keys(change.details || {}).join(', ')],
        ])
      : null;

    const content = h('div', {}, factsTable, maintenanceSection, complaintSection, changeSection);

    // No save button (null): this window is only for reading
    modal(device.asset_tag, content, null, async () => {});
  }


  /* ---------- 4. Add equipment ---------- */

  async function openAddForm() {
    // Fill the dropdowns. People pick names, and the page sends ID numbers.
    const [centres, departments, types, suppliers] = await Promise.all([
      api('/centres'), api('/departments'), api('/equipment-types'), api('/vendors'),
    ]);

    const toOptions = list => list.map(item => [item.id, item.name]);

    const boxes = {
      centre_id:         sel(toOptions(centres)),
      department_id:     sel(toOptions(departments)),
      type_id:           sel(toOptions(types)),
      asset_tag:         h('input', { required: true }),
      make:              h('input'),
      model:             h('input'),
      serial_no:         h('input'),
      supplier_id:       sel([['', '- none -'], ...toOptions(suppliers)]),
      po_number:         h('input'),
      po_date:           h('input', { type: 'date' }),
      cost:              h('input', { type: 'number', min: 0, step: '0.01' }),
      installation_date: h('input', { type: 'date' }),
      life_years:        h('input', { type: 'number', min: 0.5, step: '0.5', placeholder: 'blank = use the type default' }),
      warranty_years:    h('input', { type: 'number', min: 0, step: '0.5' }),
      warranty_expiry:   h('input', { type: 'date' }),
      remarks:           h('textarea'),
    };

    const labels = {
      centre_id: 'Centre', department_id: 'Department', type_id: 'Equipment type',
      asset_tag: 'Asset tag', make: 'Make', model: 'Model', serial_no: 'Serial number',
      supplier_id: 'Supplier', po_number: 'PO number', po_date: 'PO date', cost: 'Cost',
      installation_date: 'Installation date', life_years: 'Equipment life (years)',
      warranty_years: 'Warranty (years)',
      warranty_expiry: 'Warranty expiry (blank = installation date + warranty years)',
      remarks: 'Remarks',
    };

    async function saveNewDevice() {
      // Collect only the boxes that were filled in
      const data = {};
      for (const [field, inputBox] of Object.entries(boxes)) {
        if (inputBox.value === '') continue;
        data[field] = field.endsWith('_id') ? Number(inputBox.value) : inputBox.value;
      }

      // No expiry typed? Work it out: installation date + warranty years
      if (!data.warranty_expiry && data.installation_date && data.warranty_years) {
        const expiry = new Date(data.installation_date);
        expiry.setMonth(expiry.getMonth() + Math.round(Number(data.warranty_years) * 12));
        data.warranty_expiry = expiry.toISOString().slice(0, 10);
      }

      await send('POST', '/equipment', data);
      toast('Equipment added');
      loadEquipment();
    }

    const form = h('div', {}, Object.entries(boxes).map(([field, inputBox]) => fld(labels[field], inputBox)));
    modal('Add equipment', form, 'Save', saveNewDevice);
  }


  /* ---------- 5. Edit equipment ---------- */

  async function openEditForm(device) {
    const [current, departments, types, suppliers] = await Promise.all([
      api('/equipment/' + device.id), api('/departments'), api('/equipment-types'), api('/vendors'),
    ]);

    // Status can only be changed by hand when the device is working, on
    // standby or out of service. "Under repair" follows complaints, and
    // "condemned" has its own process.
    const statusEditable = ['working', 'standby', 'out_of_service'].includes(current.status);

    const toOptions = list => list.map(item => [item.id, item.name]);

    // Asset tag and centre are NOT here: they cannot be edited.
    const boxes = {
      department_id:     sel(toOptions(departments)),
      type_id:           sel(toOptions(types)),
      supplier_id:       sel([['', '- none -'], ...toOptions(suppliers)]),
      make:              h('input'),
      model:             h('input'),
      serial_no:         h('input'),
      po_number:         h('input'),
      po_date:           h('input', { type: 'date' }),
      cost:              h('input', { type: 'number', min: 0, step: '0.01' }),
      installation_date: h('input', { type: 'date' }),
      life_years:        h('input', { type: 'number', min: 0.5, step: '0.5' }),
      warranty_years:    h('input', { type: 'number', min: 0, step: '0.5' }),
      warranty_expiry:   h('input', { type: 'date' }),
      remarks:           h('textarea'),
    };
    if (statusEditable) {
      boxes.status = sel([['working', 'working'], ['standby', 'standby'], ['out_of_service', 'out of service']]);
    }

    const labels = {
      department_id: 'Department',
      type_id: 'Equipment type (changing it resets PM and calibration frequency)',
      supplier_id: 'Supplier', make: 'Make', model: 'Model', serial_no: 'Serial number',
      po_number: 'PO number', po_date: 'PO date', cost: 'Cost',
      installation_date: 'Installation date', life_years: 'Equipment life (years)',
      warranty_years: 'Warranty (years)', warranty_expiry: 'Warranty expiry',
      remarks: 'Remarks', status: 'Status',
    };

    // The value the device has now, as text ('' when it has none)
    function currentValue(field) {
      let value;
      if (field === 'department_id') value = current.department.id;
      else if (field === 'type_id') value = current.type.id;
      else value = current[field];
      return value == null ? '' : String(value);
    }

    // Show the current values in the boxes
    for (const [field, inputBox] of Object.entries(boxes)) {
      inputBox.value = currentValue(field);
    }

    // Is the box different from what the device has now?
    function isChanged(field, inputBox) {
      const before = currentValue(field);
      if (inputBox.type === 'number') {
        // Compare as numbers, because the server sends "90000.00" and the box holds 90000
        if (inputBox.value === '') return before !== '';
        return before === '' || Number(inputBox.value) !== Number(before);
      }
      return inputBox.value !== before;
    }

    async function saveChanges() {
      // Send ONLY what changed, so the change history shows real changes
      const changes = {};
      for (const [field, inputBox] of Object.entries(boxes)) {
        if (!isChanged(field, inputBox)) continue;
        if (inputBox.value === '') {
          changes[field] = null;                        // an emptied box clears the field
        } else if (field.endsWith('_id')) {
          changes[field] = Number(inputBox.value);
        } else {
          changes[field] = inputBox.value;
        }
      }

      if (Object.keys(changes).length === 0) {
        throw new Error('Nothing changed');
      }

      await send('PATCH', '/equipment/' + device.id, changes);
      toast('Equipment updated');
      loadEquipment();
    }

    const form = h('div', {},
      h('p', { class: 'mut' }, 'Asset tag and centre cannot be edited here.'),
      statusEditable ? null : h('p', { class: 'mut' }, 'Status is ' + current.status.replace('_', ' ') + ' and is managed elsewhere.'),
      Object.entries(boxes).map(([field, inputBox]) => fld(labels[field], inputBox))
    );
    modal('Edit ' + current.asset_tag, form, 'Save changes', saveChanges);
  }


  /* ---------- 6. Put everything on the page ---------- */

  const searchButton = h('button', { onclick: () => loadEquipment().catch(problem => toast(problem.message)) }, 'Search');

  const addButton = ADD.includes(me.role)
    ? h('button', { onclick: () => openAddForm().catch(problem => toast(problem.message)) }, 'Add equipment')
    : null;

  box.append(
    h('div', { class: 'bar' },
      filterBox('centre', 'Centre'),
      filterBox('department', 'Department'),
      filterBox('status', 'Status'),
      filterBox('coverage', 'Coverage'),
      searchButton,
      h('span', { class: 'sp' }),
      addButton
    ),
    tableArea
  );

  await loadEquipment();
}