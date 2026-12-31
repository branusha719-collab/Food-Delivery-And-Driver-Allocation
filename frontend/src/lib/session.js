// The signed-in account. Each tab keeps its own, so a customer and a driver can be open side by side.
// A new tab starts with the account that signed in last in this browser.
const KEY = 'foodgy_session';

const parse = (text) => {
  try {
    return JSON.parse(text);
  } catch {
    return null; // unreadable data counts as signed out
  }
};

const lastSignIn = () => {
  const token = localStorage.getItem('token');
  const user = parse(localStorage.getItem('user'));
  return token && user ? { token, user } : null;
};

const saved = sessionStorage.getItem(KEY);
let session = saved === null ? lastSignIn() : parse(saved);
const keep = () => sessionStorage.setItem(KEY, JSON.stringify(session));
keep();

export const getToken = () => session?.token || null;
export const getUser = () => session?.user || null;

export const saveSession = ({ token, user }) => {
  session = { token, user };
  keep();
  localStorage.setItem('token', token);
  localStorage.setItem('user', JSON.stringify(user));
};

export const clearSession = () => {
  // Another tab may have signed in with a different account since: leave that one alone.
  if (localStorage.getItem('token') === getToken()) {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
  }
  session = null;
  keep();
};
