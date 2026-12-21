import {requestApi} from '../../api/client.js';

const root = document.querySelector('[data-exercise-editor]');
const form = root.querySelector('form');
const controls = form.querySelector('fieldset');
const status = root.querySelector('[data-status]');
const save = root.querySelector('[data-save]');
const publish = root.querySelector('[data-publish]');
const dialog = root.querySelector('dialog');
const base = '/api/coach/exercises';
const languages = ['uk','en'];
const fields = ['title', 'instructions', 'coaching_cues'];
const field = (locale, name) => document.getElementById(locale+'-'+name);
const copy = (uk,en) => document.documentElement.lang === 'en' ? en : uk;
let id = root.dataset.id;
const demo = document.getElementById('demo_url');
let csrf, revision, requestKey, createKey, published, message;
let busy = true;
let dirty = false;

function info(uk,en,alert=false) {
  message = [uk,en,alert];
  status.setAttribute('role',alert?'alert':'status');
  status.textContent = copy(uk,en);
}

function heading() {
  root.querySelector('[data-heading]').textContent = id
    ? copy('Редактор вправи','Exercise editor') : copy('Нова вправа','New exercise');
  root.querySelector('[data-version]').textContent = published && !dirty
    ? copy('Опубліковано · v','Published · v')+published
    : copy('Чернетка','Draft')+(revision?' · '+revision:'');
}

function lock(value) {
  busy = value;
  controls.disabled = busy;
  save.disabled = busy || (!!revision && !dirty);
  publish.disabled = busy || (!!published && !dirty);
  form.setAttribute('aria-busy',String(busy));
  heading();
}

function invalid(input, flag) {
  const hint = document.getElementById(input.id+'-error');
  hint.hidden = !flag;
  input.setAttribute('aria-invalid',String(flag));
  hint.textContent = !flag ? '' : input === demo
    ? copy('Вкажіть посилання YouTube без додаткових параметрів.', 'Use a YouTube link without extra parameters.')
    : copy('Заповніть це поле.','Complete this field.');
}

function valid() {
  let first;
  for (const input of controls.querySelectorAll('[required]')) {
    const empty = !input.value.trim();
    invalid(input,empty);
    if (empty && !first) first = input;
  }
  const badLink = !!demo.value.trim() && !/^https:\/\/(?:youtu\.be\/|(?:www\.)?youtube\.com\/(?:watch\?v=|shorts\/))[a-zA-Z0-9_-]{11}$/.test(demo.value.trim());
  invalid(demo, badLink);
  if (!first && badLink) first = demo;
  if (first) {
    info('Перевірте позначені поля.','Check the marked fields.',true);
    first.focus();
  }
  return !first;
}

function read() {
  const translations = languages.map(locale => ({
    locale, title: field(locale,'title').value.trim(),
    instructions: field(locale,'instructions').value.trim(),
    coaching_cues: field(locale,'coaching_cues').value.trim() || null,
  }));
  return {tracking_kind:form.elements.tracking_kind.value,translations,demo_url:demo.value.trim() || null};
}

function populate(draft) {
  revision = draft.revision;
  demo.value = draft.demo_url ?? '';
  published = draft.published_version;
  form.elements.tracking_kind.value = draft.tracking_kind;
  for (const entry of draft.translations) {
    for (const name of fields) field(entry.locale,name).value = entry[name] ?? '';
  }
}

function call(path, options={}) {
  return requestApi(path,{cache:'no-store',signal:AbortSignal.timeout(10000),csrfToken:csrf,...options});
}

function failure(error) {
  if (error.status === 409) {
    info('Версія змінилася. Скопіюйте свої правки перед оновленням сторінки.',
      'The version changed. Copy your edits before reloading.',true);
  } else if ([401,403,404].includes(error.status)) {
    info('Перевірте вхід і доступ до вправи.','Check your sign-in and exercise access.',true);
  } else if (error.status === 422) {
    info('Перевірте обидві мовні версії.','Check both language versions.',true);
  } else {
    info('Немає підтвердження від сервера. Введений текст залишився у формі.',
      'No confirmation from the server. Your text is still in the form.',true);
  }
}

controls.addEventListener('input',event=>{
  if (event.target === demo) invalid(demo,false);
  if (event.target.required && event.target.value.trim()) invalid(event.target,false);
  dirty = true;
  info('Є незбережені зміни.','Unsaved changes.');
  lock(false);
});

form.addEventListener('submit',async event=>{
  event.preventDefault();
  if (busy || save.disabled || !valid()) return;
  const body = read();
  if (id) body.expected_revision = revision;
  lock(true);
  info('Зберігаємо…','Saving…');
  try {
    const headers = id ? {} : {'Idempotency-Key':createKey ??= crypto.randomUUID()};
    const draft = await call(id?base+'/'+id:base,{method:id?'PATCH':'POST',body,headers});
    id = draft.id;
    populate(draft);
    history.replaceState(null,'','/coach/exercises/'+id+'/edit?lang='+document.documentElement.lang);
    createKey = requestKey = null;
    dirty = false;
    info('Чернетку збережено.','Draft saved.');
  } catch (error) {
    failure(error);
  } finally { lock(false); }
});

publish.addEventListener('click',()=>{
  if (busy || !valid()) return;
  if (!id || dirty) {
    info('Спочатку збережіть чернетку.','Save the draft first.',true);
    save.focus();
    return;
  }
  dialog.showModal();
});
root.querySelector('[data-cancel]').addEventListener('click',()=>dialog.close());
root.querySelector('[data-confirm]').addEventListener('click',async()=>{
  if (busy || !dialog.open || dirty || !revision) return;
  dialog.close();
  lock(true);
  info('Публікуємо…','Publishing…');
  try {
    requestKey ??= crypto.randomUUID();
    const result = await call(base+'/'+id+'/publish',{
      method:'POST', body:{expected_revision:revision}, headers:{'Idempotency-Key':requestKey},
    });
    published = result.version_number;
    info('Опубліковано в каталозі.','Published in the catalog.');
  } catch (error) {
    failure(error);
  } finally { lock(false); }
});

document.addEventListener('studio:language-changed',()=>{
  heading();
  if (message) info(...message);
  for (const input of controls.querySelectorAll('[aria-invalid=true]')) invalid(input,true);
});
window.addEventListener('beforeunload',event=>{
  if (dirty || (busy && csrf)) event.preventDefault();
});
window.addEventListener('pageshow', event=>{ if (event.persisted) location.reload(); });

async function init() {
  try {
    const session = await call('/api/session');
    if (!session.authenticated || !session.csrf_token || !session.user?.id) throw {status:401};
    csrf = session.csrf_token;
    document.dispatchEvent(new CustomEvent('studio:account',{detail:{id:session.user.id+':coach'}}));
    if (id) populate(await call(base+'/'+id));
    if (published) info('Опубліковано в каталозі.','Published in the catalog.');
    else info('Чернетку бачите лише ви.','Only you can see this draft.');
    lock(false);
  } catch (error) {
    csrf = null;
    failure(error);
  }
}
init();
