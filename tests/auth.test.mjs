import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import ts from 'typescript';

// Run the actual browser-independent TypeScript auth flow with Node 22 too.
const source = await readFile(new URL('../src/auth.ts', import.meta.url), 'utf8');
const js = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext } }).outputText;
const { authIssue, submitCredentials, sendAuthEmail, saveRecoveredPassword, authCallback } =
  await import('data:text/javascript;base64,' + Buffer.from(js).toString('base64'));
const redirect = 'http://localhost:5173/';

test('wrong credentials and unconfirmed email have distinct actionable Vietnamese errors', () => {
  const wrong = authIssue({ code: 'invalid_credentials', message: 'Invalid login credentials' });
  assert.equal(wrong.confirmEmail, false);
  assert.match(wrong.message, /Email hoặc mật khẩu/);
  assert.match(wrong.message, /Quên mật khẩu/);
  assert.equal(authIssue(new Error('Invalid login credentials')).code, 'invalid_credentials');
  const confirmation = authIssue({ code: 'email_not_confirmed' });
  assert.equal(confirmation.confirmEmail, true);
  assert.match(confirmation.message, /Gửi lại email xác nhận/);
  assert.doesNotMatch(authIssue(new Error('private server secret')).message, /private server secret/);
  assert.equal(authIssue({code:429,status:429}).rateLimited,true);
});

test('login normalizes email but preserves spaces and short existing passwords', async () => {
  let sent;
  const outcome = await submitCredentials({ signInWithPassword: async value => {
    sent = value; return { data: { session: { user: { id: 'test' } } }, error: null };
  } }, 'login', ' person@example.com ', ' pass ', redirect);
  assert.equal(outcome, 'signed_in');
  assert.deepEqual(sent, { email: 'person@example.com', password: ' pass ' });
});

test('signup without a session requires email confirmation and is never treated as login', async () => {
  let sent;
  const outcome = await submitCredentials({ signUp: async value => {
    sent = value; return { data: { user: { id: 'possibly-obfuscated' }, session: null }, error: null };
  } }, 'signup', ' person@example.com ', 'long-password', redirect);
  assert.equal(outcome, 'confirm_email');
  assert.equal(sent.options.emailRedirectTo, redirect);
  assert.equal(sent.email, 'person@example.com');
});

test('auth code survives failed login instead of becoming an untyped English error', async () => {
  const original = { code: 'email_not_confirmed', message: 'Email not confirmed' };
  await assert.rejects(submitCredentials({ signInWithPassword: async () => ({ error: original }) },
    'login', 'person@example.com', 'password', redirect), value => value === original);
  await assert.rejects(submitCredentials({ signInWithPassword: async () => ({ error: null, data: { session: null } }) },
    'login', 'person@example.com', 'password', redirect), value => value.code === 'session_not_found');
});

test('resend and recovery use the correct auth API, return URL and no password', async () => {
  const calls = [];
  const auth = {
    resend: async value => { calls.push(value); return { error: null }; },
    resetPasswordForEmail: async (email, options) => { calls.push({ email, ...options }); return { error: null }; },
  };
  await sendAuthEmail(auth, 'confirmation', ' person@example.com ', redirect);
  await sendAuthEmail(auth, 'recovery', ' person@example.com ', redirect);
  assert.deepEqual(calls, [
    { type: 'signup', email: 'person@example.com', options: { emailRedirectTo: redirect } },
    { email: 'person@example.com', redirectTo: redirect },
  ]);
  await assert.rejects(sendAuthEmail({ resend: async () => ({ error: { code: 'over_email_send_rate_limit', status: 429 } }) },
    'confirmation', 'person@example.com', redirect), error => authIssue(error).rateLimited);
});

test('password recovery rejects mismatches and missing verified sessions before changing a password', async () => {
  let updates = 0;
  const auth = { getUser: async () => ({ data: { user: null }, error: null }), updateUser: async () => { updates++; } };
  await assert.rejects(saveRecoveredPassword(auth, 'new-password', 'different-password'), error => error.code === 'password_mismatch');
  await assert.rejects(saveRecoveredPassword(auth, 'short', 'short'), error => error.code === 'weak_password');
  await assert.rejects(saveRecoveredPassword(auth, 'new-password', 'new-password'), error => error.code === 'session_not_found');
  assert.equal(updates, 0);
  auth.getUser = async () => ({ data: { user: { id: 'verified' } }, error: null });
  auth.updateUser = async value => { updates++; assert.deepEqual(value, { password: 'new-password' }); return { error: null }; };
  await saveRecoveredPassword(auth, 'new-password', 'new-password');
  assert.equal(updates, 1);
});

test('recovery and expired email callbacks are recognized without reflecting URL secrets', () => {
  assert.deepEqual(authCallback('#type=recovery&access_token=private-token&refresh_token=private-refresh'), { recovery: true, error: '' });
  assert.equal(authCallback('#type=recovery').recovery, false);
  const expired = authCallback('#error=access_denied&error_code=otp_expired&error_description=private-token');
  assert.match(expired.error, /hết hạn/);
  assert.equal(expired.recovery, false);
  assert.doesNotMatch(expired.error, /private-token/);
  assert.doesNotMatch(authCallback('#error=private-token').error, /private-token/);
});
