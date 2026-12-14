/*
 * users.js  -  the Users tab (HOD and admin only)
 * ------------------------------------------------------------------
 * Shows people who created an account and are waiting for approval.
 * The HOD can:
 *   - Approve : choose their role and confirm their centre, then they can log in
 *   - Reject  : delete the request
 *
 * The server only allows the HOD and admin to do this. The tab is
 * also hidden from everyone else (see boot() in app.js).
 */

async function viewUsers(box) {
  const tableArea = h('div');


  /* ---------- 1. Load the waiting requests and draw the table ---------- */

  async function loadRequests() {
    const requests = await api('/users/pending');

    function buttonsFor(request) {
      return h('div', { class: 'row' },
        h('button', { class: 'sm', onclick: () => openApproveForm(request).catch(problem => toast(problem.message)) }, 'Approve'),
        h('button', { class: 'sm sec', onclick: () => openRejectForm(request) }, 'Reject')
      );
    }

    const columns = [
      ['Name',         request => request.full_name],
      ['Email',        request => request.email],
      ['Asked for',    request => request.signup_note || ''],
      ['Requested on', request => new Date(request.created_at).toLocaleDateString()],
      ['',             request => buttonsFor(request)],
    ];
    tableArea.replaceChildren(table(columns, requests));
  }


  /* ---------- 2. Approve: choose a role and confirm the centre ---------- */

  async function openApproveForm(request) {
    const centres = await api('/centres');

    const roleDropdown = sel([
      ['technician', 'Technician'],
      ['bme_engineer', 'BME engineer'],
      ['department_user', 'Department user (can only raise complaints)'],
    ], 'technician');

    // The centre the person asked for is already selected
    const centreDropdown = sel(centres.map(centre => [centre.id, centre.name]), request.centre_id || '');

    async function approve() {
      await send('POST', `/users/${request.id}/approve`, {
        role: roleDropdown.value,
        centre_id: Number(centreDropdown.value),
      });
      toast(request.full_name + ' can now log in');
      loadRequests();
    }

    const form = h('div', {},
      h('p', { class: 'mut' }, `${request.full_name} (${request.email}) asked for: ${request.signup_note || 'not stated'}`),
      fld('Role', roleDropdown),
      fld('Centre (the person will only see this centre)', centreDropdown)
    );
    modal('Approve account', form, 'Approve', approve);
  }


  /* ---------- 3. Reject: delete the request ---------- */

  function openRejectForm(request) {
    async function reject() {
      await api(`/users/${request.id}/reject`, { method: 'POST' });
      toast('Request rejected');
      loadRequests();
    }
    const message = h('p', {}, `Delete the request from ${request.full_name} (${request.email})? They would have to create a new account.`);
    modal('Reject request', message, 'Reject', reject);
  }


  /* ---------- 4. Put it on the page ---------- */

  box.append(
    h('p', { class: 'mut' }, 'People who created an account and are waiting for approval. Until you approve them, they cannot log in.'),
    tableArea
  );
  await loadRequests();
}

