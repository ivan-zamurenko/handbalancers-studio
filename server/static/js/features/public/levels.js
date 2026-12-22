// The level describes a programme. It never grants access or edits the questionnaire.
const rail = document.querySelector('[data-route-rail]');
if (rail) {
  const tabs = [...rail.querySelectorAll('[data-route-choice]')];
  const panels = tabs.map(tab => document.querySelector(tab.hash));
  function select(index, focus = false) {
    tabs.forEach((tab, i) => {
      tab.setAttribute('aria-selected', String(i === index));
      tab.tabIndex = i === index ? 0 : -1;
      panels[i].hidden = i !== index;
    });
    if (focus) tabs[index].focus({preventScroll: true});
  }
  rail.setAttribute('role','tablist');
  tabs.forEach((tab, index) => {
    tab.setAttribute('role', 'tab');
    tab.setAttribute('aria-controls', panels[index].id);
    panels[index].setAttribute('role', 'tabpanel');
    tab.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      select(index, true);
    });
    tab.addEventListener('keydown', event => {
      const next = {
        Home: 0, End: tabs.length - 1, ArrowLeft: (index + tabs.length - 1) % tabs.length,
        ArrowRight: (index + 1) % tabs.length, ' ': index,
      }[event.key];
      if (!Number.isInteger(next)) return;
      event.preventDefault();
      select(next, true);
    });
  });
  const fromHash = () => tabs.findIndex(tab => tab.hash === location.hash);
  select(Math.max(0, fromHash()));
  window.addEventListener('hashchange', () => {
    if (fromHash() !== -1) select(fromHash());
  });
}
