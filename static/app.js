/*
 * app.js  -  starts the app  (loaded LAST)
 * ------------------------------------------------------------------
 * What happens when you open the page:
 *
 *   1. boot() asks the server "who am I?" using the saved login token.
 *   2. If the token is missing or wrong, the login form is shown.
 *   3. If it is fine, the page draws the header, the tab buttons,
 *      and the first tab.
 *
 * This file also holds the header buttons: the duty switch and the
 * notifications bell.
 */


/* ================================================================
   1. THE TABS
   ================================================================
   Each tab is [button text, function that draws it].
   The drawing functions live in the other files
   (equipment.js, complaints.js, maintenance.js, suppliers.js).
   To add a new tab, add one line here. */

const TABS = [
  ['Equipment',   viewEquip],
  ['Complaints',  viewComp],
  ['Maintenance', viewMaint],
  ['Suppliers',   viewVend],
];


/* ================================================================
   2. THE LOGIN FORM
   ================================================================ */

// The "Create account" form. The account stays locked until a manager approves it.
async function openSignupForm() {
  const options = await api('/auth/signup-options');

  const nameBox = h('input', { required: true, minlength: 2 });
  const emailBox = h('input', { type: 'email', required: true });
  const passwordBox = h('input', { type: 'password', required: true, minlength: 8, autocomplete: 'new-password' });
  const centreDropdown = sel(options.centres.map(centre => [centre.id, centre.name]));
  const departmentDropdown = sel(options.departments.map(department => [department.id, department.name]));

  async function submit() {
    const answer = await send('POST', '/auth/signup', {
      full_name: nameBox.value,
      email: emailBox.value,
      password: passwordBox.value,
      centre_id: Number(centreDropdown.value),
      department_id: Number(departmentDropdown.value),
    });
    toast(answer.message);
  }

  const form = h('div', {},
    h('p', { class: 'mut' }, 'After you create your account, a manager must approve it before you can log in. The password needs 8 or more characters, with letters and numbers.'),
    fld('Full name', nameBox),
    fld('Email', emailBox),
    fld('Password', passwordBox),
    fld('Centre', centreDropdown),
    fld('Department', departmentDropdown)
  );
  modal('Create account', form, 'Create account', submit);
}


function showLogin(message) {
  const emailBox = h('input', { type: 'email', required: true, autocomplete: 'username' });
  const passwordBox = h('input', { type: 'password', required: true, autocomplete: 'current-password' });
  const errorLine = h('p', { class: 'err' }, message || '');

  async function handleLogin(event) {
    event.preventDefault();                    // stop the browser reloading the page
    errorLine.textContent = '';
    try {
      // The login route expects a plain form (not JSON), with the email in "username"
      const answer = await api('/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams({ username: emailBox.value, password: passwordBox.value }),
      });
      token = answer.access_token;
      sessionStorage.setItem('t', token);      // remember it until this tab is closed
      boot();
    } catch (problem) {
      errorLine.textContent = problem.message;
    }
  }

  $('#app').replaceChildren(
    h('form', { class: 'card', onsubmit: handleLogin },
      h('h2', {}, 'BME Asset Management'),
      fld('Email', emailBox),
      fld('Password', passwordBox),
      errorLine,
      h('div', { class: 'row end' },
        h('button', { type: 'button', class: 'sec', onclick: () => openSignupForm().catch(problem => toast(problem.message)) }, 'Create account'),
        h('button', {}, 'Log in')
      )
    )
  );
}


/* ================================================================
   3. DRAWING THE PAGE AFTER LOGIN
   ================================================================ */

let bell;            // the Notifications button in the header
let dutyButton;      // the On duty / Off duty button in the header
let bellTimer;       // checks for new notifications every 30 seconds

async function boot() {
  // Who am I? If the server does not accept the token, show the login form.
  try {
    me = await api('/auth/me');
  } catch (problem) {
    showLogin(problem.message);
    return;
  }

  // The Users tab is only for the HOD and admin
  if (HOD.includes(me.role) && !TABS.some(tabInfo => tabInfo[0] === 'Users')) {
    TABS.push(['Users', viewUsers]);
  }

  // Ward staff only see the Complaints tab
  if (me.role === 'department_user') {
    TABS.splice(0, TABS.length, ['Complaints', viewComp]);
    tab = 0;
  }

  bell = h('button', { class: 'sec', onclick: showNotifications }, 'Notifications');
  dutyButton = h('button', { class: 'sec', onclick: toggleDuty }, '');

  const header = h('header', {},
    h('h1', {}, 'BME Asset Management'),
    canWork() ? dutyButton : null,                 // only BME staff have a duty switch
    bell,
    h('span', { class: 'mut' }, me.full_name + ' (' + me.role.replace('_', ' ') + ')'),
    h('button', { class: 'sec', onclick: logout }, 'Log out')
  );

  $('#app').replaceChildren(header, h('nav', { id: 'nav' }), h('main', { id: 'main' }));

  drawTabButtons();
  showCurrentTab();
  refreshBell();
  if (canWork()) {
    loadDuty();
  }

  clearInterval(bellTimer);
  bellTimer = setInterval(refreshBell, 30000);     // every 30 seconds
}

// The row of tab buttons. The open tab is highlighted ("on").
function drawTabButtons() {
  const buttons = TABS.map((tabInfo, index) => {
    function openThisTab() {
      tab = index;
      drawTabButtons();
      showCurrentTab();
    }
    return h('button', { class: index === tab ? 'on' : 'sec', onclick: openThisTab }, tabInfo[0]);
  });
  $('#nav').replaceChildren(...buttons);
}

// Empty the main area and let the open tab fill it.
function showCurrentTab() {
  const main = $('#main');
  main.replaceChildren();

  const drawTab = TABS[tab][1];
  drawTab(main).catch(problem => {
    main.replaceChildren(h('p', { class: 'err' }, problem.message));
  });
}


/* ================================================================
   4. NOTIFICATIONS BELL
   ================================================================ */

// Ask the server how many unread notifications there are, and show the number.
async function refreshBell() {
  try {
    const answer = await api('/notifications/unread-count');
    const badge = answer.unread ? h('span', { class: 'badge' }, answer.unread) : '';
    bell.replaceChildren('Notifications', badge);
  } catch {
    // A failed check is not worth a message. We try again in 30 seconds.
  }
}

// Open the list of notifications in a pop-up.
async function showNotifications() {
  const notifications = await api('/notifications?limit=50');

  let content;
  if (notifications.length === 0) {
    content = h('p', { class: 'mut' }, 'No notifications');
  } else {
    content = notifications.map(note =>
      h('div', { class: 'item' },
        h('div', { class: note.is_read ? 'mut' : '' }, note.message),
        h('small', { class: 'mut' }, new Date(note.created_at).toLocaleString())
      )
    );
  }

  async function markAllRead() {
    await api('/notifications/read-all', { method: 'POST' });
    refreshBell();
  }

  modal('Notifications', h('div', {}, content), 'Mark all read', markAllRead);
}


/* ================================================================
   5. ON DUTY / OFF DUTY SWITCH
   ================================================================ */

async function loadDuty() {
  try {
    const status = await api('/duty/me');
    duty = status.on_duty;
    dutyButton.textContent = duty ? 'On duty (tap to go off)' : 'Off duty (tap to go on)';
    dutyButton.className = duty ? '' : 'sec';
  } catch {
    // Leave the button as it is
  }
}

async function toggleDuty() {
  try {
    await api('/duty/' + (duty ? 'off' : 'on'), { method: 'POST' });
    loadDuty();
  } catch (problem) {
    toggleDutyError(problem);
  }
}

function toggleDutyError(problem) {
  toast(problem.message);
}


/* ================================================================
   6. START
   ================================================================ */

boot();