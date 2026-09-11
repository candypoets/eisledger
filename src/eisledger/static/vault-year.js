// Submit only the current page's supported year/filter fields.
for (const form of document.querySelectorAll('form.year-picker')) {
  const select = form.elements.namedItem('year');
  if (!select || form.dataset.yearNavigationReady) continue;
  form.dataset.yearNavigationReady = 'true';
  let submitting = false;
  let currentYear = select.value;
  form.addEventListener('submit', (event) => {
    if (submitting) event.preventDefault();
    else submitting = true;
  });
  select.addEventListener('change', () => {
    if (!submitting && select.value !== currentYear) form.requestSubmit();
  });
  window.addEventListener('pageshow', () => {
    submitting = false;
    currentYear = select.value;
  });
}
