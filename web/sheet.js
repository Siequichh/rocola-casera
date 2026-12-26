api('address').then(a => {
  $('url').textContent = t("If the code won't scan, type {}", a.url);
  if (a.tv) $('tv').textContent = a.tv;
  if (a.party) document.querySelector('.brand').textContent = a.party;
});
$('print').onclick = () => print();
