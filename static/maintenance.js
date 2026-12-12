/*
 * maintenance.js  -  the Maintenance tab
 * ------------------------------------------------------------------
 * Two parts:
 *
 *   1. "Record for any device"  - pick a device and record a PM or calibration
 *   2. The DUE LIST             - every PM / calibration due soon, plus all overdue
 *
 * Recording a PM opens the checklist form: one pass / fail / na answer
 * for every item on the checklist. The server works out the overall result
 * (any "fail" makes the whole PM "fail"), so nobody types it by hand.
 *
 * Nobody types a due date either. After a PM is saved, the database
 * calculates the next due date by itself.
 */

async function viewMaint(box) {

  /* ---------- 1. The due list ---------- */

  const daysDropdown = sel([[7, 'Next 7 days'], [30, 'Next 30 days'], [90, 'Next 90 days']], 30);
  const tableArea = h('div');

  async function loadDueList() {
    const dueItems = await api('/maintenance/due?' + qs({ days: daysDropdown.value }));

    // "3 overdue" in red, or just the number of days left
    function daysLeftText(item) {
      if (item.days_left < 0) {
        return h('span', { class: 'late' }, `${-item.days_left} overdue`);
      }
      return h('span', {}, item.days_left);
    }

    function recordButton(item) {
      if (!canWork()) {
        return '';
      }
      return h('button', {
        class: 'sm',
        onclick: () => openRecordForm(item).catch(problem => toast(problem.message)),
      }, 'Record');
    }

    const columns = [
      ['Device',     item => item.asset_tag],
      ['Centre',     item => item.centre_location],
      ['Department', item => item.department],
      ['Equipment',  item => item.equipment],
      ['Kind',       item => item.kind],
      ['Last done',  item => item.last_done || ''],
      ['Due',        item => item.due_on],
      ['Days left',  item => daysLeftText(item)],
      ['',           item => recordButton(item)],
    ];
    tableArea.replaceChildren(table(columns, dueItems));
  }

  daysDropdown.addEventListener('change', () => loadDueList().catch(problem => toast(problem.message)));


  /* ---------- 2. The checklist form ---------- */

  // Today's date as YYYY-MM-DD, in the computer's own time zone
  function todayText() {
    const now = new Date();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const day = String(now.getDate()).padStart(2, '0');
    return `${now.getFullYear()}-${month}-${day}`;
  }

  /*
   * target = { equipment_id, kind ('PM' or 'CALIBRATION'), asset_tag }
   * It comes from a row of the due list, or from the "any device" bar.
   */
  async function openRecordForm(target) {
    const today = todayText();
    const dateBox = h('input', { type: 'date', max: today, value: today, required: true });

    // Ask the server for the checklist of this device's type
    const checklist = await api(`/checklists/equipment/${target.equipment_id}?kind=${target.kind}`);
    const items = checklist.items;

    const form = h('div', {}, fld('Date work was done', dateBox));

    // Used when the type has a checklist: one entry per item
    const answerRows = [];

    // Used when the type has no checklist
    let resultDropdown = null;
    let findingsBox = null;

    if (items.length > 0) {
      // A shortcut button, to save 26 clicks. The person still has to press it on purpose.
      function markAllPass() {
        form.querySelectorAll('input[value=pass]').forEach(radio => { radio.checked = true; });
      }
      form.append(h('div', { class: 'bar' },
        h('button', { type: 'button', class: 'sec sm', onclick: markAllPass }, 'Mark all pass')
      ));

      let lastSection = null;
      for (const item of items) {
        // A new heading whenever the group changes (Safety checks / Maintenance checks)
        if (item.section !== lastSection) {
          lastSection = item.section;
          form.append(h('div', { class: 'sec-h' }, item.section || 'Checks'));
        }

        const radioName = 'item' + item.id;                 // radios with one name = pick one
        const remarkBox = h('input', { type: 'text', placeholder: 'Remark (required if fail)' });

        function radio(value) {
          return h('label', {},
            h('input', { type: 'radio', name: radioName, value: value, required: true, style: 'width:auto' }),
            ' ' + value + ' '
          );
        }

        answerRows.push({ item: item, remarkBox: remarkBox, radioName: radioName });

        form.append(
          h('div', { class: 'item' },
            h('div', { class: 'row' },
              h('span', {}, item.text),
              h('span', { class: 'r' }, radio('pass'), radio('fail'), radio('na'))
            ),
            remarkBox
          )
        );
      }
    } else {
      resultDropdown = sel([['pass', 'pass'], ['fail', 'fail'], ['follow_up', 'follow up']]);
      findingsBox = h('textarea');
      form.append(
        h('p', { class: 'mut' }, 'No checklist for this equipment type.'),
        fld('Result', resultDropdown),
        fld('Findings (required unless pass)', findingsBox)
      );
    }

    async function saveRecord() {
      const data = {
        equipment_id: target.equipment_id,
        kind: target.kind,
        done_on: dateBox.value,
      };

      if (items.length > 0) {
        // Read the chosen radio button of every item
        data.checklist = answerRows.map(row => {
          const chosen = form.querySelector(`input[name=${row.radioName}]:checked`);
          return {
            item_id: row.item.id,
            result: chosen.value,
            remark: row.remarkBox.value || null,
          };
        });
      } else {
        data.result = resultDropdown.value;
        data.findings = findingsBox.value || null;
      }

      await send('POST', '/maintenance', data);     // the server checks everything again
      toast('Maintenance recorded');
      loadDueList();
    }

    modal(`Record ${target.kind}: ${target.asset_tag}`, form, 'Save record', saveRecord);
  }


  /* ---------- 3. "Record for any device" bar ---------- */
  // The due list only shows devices that are due. This bar covers all others,
  // for example a device that has never had a PM recorded.

  const deviceDropdown = h('select', {});
  const kindDropdown = sel([['PM', 'PM'], ['CALIBRATION', 'Calibration']]);

  api('/equipment?limit=200').then(devices => {
    const options = devices.map(device =>
      h('option', { value: device.id, 'data-tag': device.asset_tag }, `${device.asset_tag} - ${device.type.name}`)
    );
    deviceDropdown.replaceChildren(...options);
  });

  function recordForChosenDevice() {
    const chosen = deviceDropdown.selectedOptions[0];
    if (!chosen) {
      return;
    }
    openRecordForm({
      equipment_id: Number(deviceDropdown.value),
      kind: kindDropdown.value,
      asset_tag: chosen.dataset.tag,
    }).catch(problem => toast(problem.message));
  }


  /* ---------- 4. Put everything on the page ---------- */

  if (canWork()) {
    box.append(
      h('div', { class: 'bar' },
        h('span', { class: 'mut' }, 'Record for any device:'),
        deviceDropdown,
        kindDropdown,
        h('button', { onclick: recordForChosenDevice }, 'Record')
      )
    );
  }

  box.append(
    h('div', { class: 'bar' }, daysDropdown, h('span', { class: 'mut' }, 'Includes everything overdue')),
    tableArea
  );

  await loadDueList();
}