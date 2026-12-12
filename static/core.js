/*
 * core.js  -  the shared toolbox
 * ------------------------------------------------------------------
 * Every tab (Equipment, Complaints, ...) uses the tools in this file.
 * Nothing here draws a whole page. It only gives small, reusable tools:
 *
 *   h()      build a piece of the page (a button, a table cell, ...)
 *   api()    talk to the server
 *   send()   send data to the server (add / change something)
 *   modal()  open a pop-up form
 *   table()  draw a table
 *   toast()  show a small message at the bottom
 */


/* ================================================================
   1. THE SIGNED-IN USER
   ================================================================ */

// The login token proves who we are. We keep it in sessionStorage,
// which the browser clears when the tab is closed.
let token = sessionStorage.getItem('t');

// Details of the signed-in person (name, role, ...). Filled in after login.
let me = null;

// Which tab is open: 0 = Equipment, 1 = Complaints, and so on.
let tab = 0;

// Is the signed-in person currently "on duty"?
let duty = false;


/* ================================================================
   2. ROLES  (who is allowed to see which buttons)
   ================================================================
   Hiding a button is only for convenience. The SERVER checks every
   request again, so a hidden button cannot be bypassed. */

const WORK = ['admin', 'bme_head', 'bme_engineer', 'technician'];  // can do repair work
const MAN  = ['admin', 'bme_head', 'bme_engineer'];                // can manage (assign, add, edit)
const ADD  = MAN;                                                  // can add equipment
const HOD  = ['admin', 'bme_head'];                                // can do everything

function canWork() { return WORK.includes(me.role); }
function canMan()  { return MAN.includes(me.role); }


/* ================================================================
   3. SMALL HELPERS
   ================================================================ */

// $('#app') finds the page element with id="app".
function $(selector) {
  return document.querySelector(selector);
}

/*
 * h()  -  build a piece of the page.
 *
 *   h('button', { class: 'sm', onclick: doSomething }, 'Save')
 *
 * is the same as writing this in HTML:
 *
 *   <button class="sm">Save</button>   (and doSomething runs on click)
 *
 * Part 1: the tag name           'button'
 * Part 2: its settings           { class: 'sm', onclick: ... }
 * Part 3...: what goes inside    'Save'   (text or other pieces)
 *
 * SAFETY: text is added as plain text, never as HTML. So if someone types
 * <script> in a complaint, it is shown as words and cannot run.
 */
function h(tagName, settings = {}, ...children) {
  const element = document.createElement(tagName);

  // Apply every setting
  for (const [name, value] of Object.entries(settings)) {
    if (name === 'class') {
      element.className = value;                             // class="..."
    } else if (name.startsWith('on')) {
      element.addEventListener(name.slice(2), value);        // onclick -> "click" event
    } else if (value !== false && value != null) {
      element.setAttribute(name, value === true ? '' : value);
    }
  }

  // Put the contents inside
  for (const child of children.flat()) {
    if (child == null) continue;                             // skip empty things
    if (child.nodeType) {
      element.append(child);                                 // it is already a page piece
    } else {
      element.append(document.createTextNode(child));        // it is text
    }
  }

  return element;
}

// A small coloured label, such as "open" or "working".
function pill(text) {
  return h('span', { class: 'pill ' + text }, String(text).replaceAll('_', ' '));
}

// A form row: a small label on top and the input box below it.
function fld(labelText, inputBox) {
  return h('div', {}, h('label', {}, labelText), inputBox);
}

/*
 * sel()  -  build a dropdown.
 *
 *   sel([[1, 'LB Nagar'], [2, 'Madhapur']], 2)
 *
 * Each option is [value, label]. The person sees the label,
 * and the page sends the value (the ID number).
 */
function sel(options, selectedValue = '') {
  const dropdown = h('select', {});
  for (const [value, label] of options) {
    const isSelected = (value == selectedValue);
    dropdown.append(h('option', { value: value, selected: isSelected }, label));
  }
  return dropdown;
}

/*
 * table()  -  draw a table.
 *
 *   table(
 *     [ ['Name', row => row.name], ['Phone', row => row.phone] ],   <- the columns
 *     rows                                                          <- the data
 *   )
 *
 * Each column is [heading, a small function that says what to show for a row].
 * An optional third item is a CSS class for the cells.
 */
function table(columns, rows) {
  const headingCells = columns.map(column => h('th', {}, column[0]));

  let bodyRows;
  if (rows.length === 0) {
    bodyRows = [
      h('tr', {}, h('td', { colspan: columns.length, class: 'mut' }, 'Nothing to show')),
    ];
  } else {
    bodyRows = rows.map(row =>
      h('tr', {}, columns.map(column =>
        h('td', { class: column[2] || '' }, column[1](row))
      ))
    );
  }

  return h('div', { class: 'wrap' },
    h('table', {},
      h('thead', {}, h('tr', {}, headingCells)),
      h('tbody', {}, bodyRows)
    )
  );
}

// qs({a: 1, b: ''})  ->  "a=1"   (builds the "?a=1&..." part of a web address)
// Empty values are left out, so unused filters are not sent.
function qs(values) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value === '' || value === false || value == null) continue;
    params.set(key, value);
  }
  return params.toString();
}


/* ================================================================
   4. TOAST  (the small message at the bottom)
   ================================================================ */

let toastTimer;

function toast(message) {
  const box = $('#toast');
  box.textContent = message;
  box.style.display = 'block';
  clearTimeout(toastTimer);                                  // restart the timer
  toastTimer = setTimeout(() => { box.style.display = 'none'; }, 3200);
}

// Safety net: if any error is not handled anywhere else, show it
// instead of failing silently.
window.addEventListener('unhandledrejection', event => {
  toast('Error: ' + ((event.reason && event.reason.message) || event.reason));
});
window.addEventListener('error', event => {
  toast('Error: ' + event.message);
});


/* ================================================================
   5. TALKING TO THE SERVER
   ================================================================ */

/*
 * api()  -  ask the server for something (or tell it to do something).
 *
 *   const devices = await api('/equipment');
 *
 * What it does for us, every time:
 *   1. adds our login token, so the server knows who is asking
 *   2. if the server says "not logged in" (401), sends us to the login page
 *   3. if the server sends an error, turns it into a readable message
 *   4. otherwise returns the answer
 *
 * "async / await" means: wait here until the server answers,
 * then carry on with the next line.
 */
async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (token) {
    headers.Authorization = 'Bearer ' + token;
  }

  const response = await fetch(path, { ...options, headers: headers });

  // Token missing, wrong, or expired
  if (response.status === 401 && !path.startsWith('/auth/login')) {
    logout();
    throw new Error('Session expired. Please log in again.');
  }

  // Read the answer (some answers have no body, so a failure here is fine)
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  // The server said no: build a readable message
  if (!response.ok) {
    let message = data && data.detail;
    if (Array.isArray(message)) {
      // A list of field problems, such as "cost: must be 0 or more"
      message = message
        .map(problem => (problem.loc || []).slice(1).join('.') + ': ' + problem.msg)
        .join('; ');
    }
    throw new Error(message || 'Error ' + response.status);
  }

  return data;
}

/*
 * send()  -  send data to the server as JSON.
 *
 *   await send('POST', '/vendors', { name: 'Philips' });   // add something new
 *   await send('PATCH', '/vendors/3', { phone: '123' });   // change something
 */
function send(method, path, body) {
  return api(path, {
    method: method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

// Forget the token and show the login page.
function logout() {
  token = null;
  sessionStorage.removeItem('t');
  me = null;
  showLogin();            // this function lives in app.js
}


/* ================================================================
   6. POP-UP FORMS
   ================================================================ */

/*
 * modal()  -  open a pop-up window with a form.
 *
 *   modal('Add supplier', formContents, 'Save', async () => { ...save it... });
 *
 *   title       the heading
 *   content     what goes inside (input boxes)
 *   buttonText  the text on the main button (null = no main button)
 *   onSave      what to do when the person presses it
 *
 * If onSave fails (for example the server says "name already exists"),
 * the message appears in red inside the window and the window STAYS OPEN,
 * so the person can fix it and try again. It closes only after success.
 */
function modal(title, content, buttonText, onSave) {
  const dialog = h('dialog');
  const errorLine = h('p', { class: 'err' });

  async function handleSubmit(event) {
    event.preventDefault();                  // stop the browser reloading the page
    errorLine.textContent = '';
    try {
      await onSave();
      dialog.close();                        // success: close the window
    } catch (problem) {
      errorLine.textContent = problem.message;
    }
  }

  const closeButton = h('button', { type: 'button', class: 'sec', onclick: () => dialog.close() }, 'Close');
  const saveButton = buttonText ? h('button', {}, buttonText) : null;

  dialog.append(
    h('form', { onsubmit: handleSubmit },
      h('h3', {}, title),
      content,
      errorLine,
      h('div', { class: 'row end' }, closeButton, saveButton)
    )
  );

  dialog.addEventListener('close', () => dialog.remove());   // tidy up afterwards
  document.body.append(dialog);
  dialog.showModal();
}