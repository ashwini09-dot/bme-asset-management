/*
 * suppliers.js  -  the Suppliers tab
 * ------------------------------------------------------------------
 * Shows the list of suppliers, with buttons to add and edit.
 *
 * This is the SIMPLEST tab, so read it first. The other tabs follow
 * the same pattern:
 *
 *   1. build the empty area where the table will go
 *   2. a function that asks the server for data and draws it
 *   3. a function that opens a form to add or change something
 *   4. put the buttons and the area on the page, then load the data
 *
 * app.js calls viewVend(box) when you click the "Suppliers" tab.
 * "box" is the empty area of the page that this tab fills.
 */

async function viewVend(box) {

  // 1. The area where the table will be drawn
  const tableArea = h('div');


  // 2. Ask the server for the suppliers and draw the table
  async function loadSuppliers() {
    const suppliers = await api('/vendors');

    // Only the HOD and admin may edit, so only they get the Edit button
    function editButtonFor(supplier) {
      if (!HOD.includes(me.role)) {
        return '';
      }
      return h('button', { class: 'sm', onclick: () => openForm(supplier) }, 'Edit');
    }

    const columns = [
      ['Supplier', supplier => supplier.name],
      ['Contact',  supplier => supplier.contact_person || ''],
      ['Phone',    supplier => supplier.phone || ''],
      ['Email',    supplier => supplier.email || ''],
      ['',         supplier => editButtonFor(supplier)],
    ];

    tableArea.replaceChildren(table(columns, suppliers));
  }


  // 3. The pop-up form. supplier = null means "add a new one",
  //    otherwise it is the supplier being edited.
  function openForm(supplier) {
    const isEdit = (supplier !== null);

    // The current value of a field, or '' when adding a new supplier
    function current(field) {
      return (supplier && supplier[field]) || '';
    }

    const boxes = {
      name:           h('input', { required: true, minlength: 2, value: current('name') }),
      contact_person: h('input', { value: current('contact_person') }),
      phone:          h('input', { value: current('phone') }),
      email:          h('input', { type: 'email', value: current('email') }),
    };

    const form = h('div', {},
      fld('Supplier name',   boxes.name),
      fld('Contact person',  boxes.contact_person),
      fld('Phone',           boxes.phone),
      fld('Email',           boxes.email)
    );

    async function save() {
      // Collect what was typed. An empty box becomes null (meaning "no value").
      const data = {};
      for (const [field, inputBox] of Object.entries(boxes)) {
        data[field] = inputBox.value.trim() || null;
      }

      const method = isEdit ? 'PATCH' : 'POST';
      const path   = isEdit ? '/vendors/' + supplier.id : '/vendors';

      await send(method, path, data);      // if the server refuses, this throws and the form shows the message
      toast('Supplier saved');
      loadSuppliers();                     // redraw the table with the change
    }

    modal(isEdit ? 'Edit supplier' : 'Add supplier', form, 'Save', save);
  }


  // 4. Put the "Add supplier" button and the table area on the page.
  //    Engineers, HOD and admin may add suppliers.
  const addButton = MAN.includes(me.role)
    ? h('button', { onclick: () => openForm(null) }, 'Add supplier')
    : null;

  box.append(
    h('div', { class: 'bar' }, h('span', { class: 'sp' }), addButton),
    tableArea
  );

  await loadSuppliers();
}