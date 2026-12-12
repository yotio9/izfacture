const moneyFmt = value => new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 }).format(Math.round(value || 0));

function toast(message) {
  const el = document.getElementById('toast');
  if (!el) return;
  el.textContent = message;
  el.classList.add('show');
  clearTimeout(window.toastTimer);
  window.toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
}

function filterInvoices() {
  const filter = document.querySelector('.filter.active')?.dataset.filter || 'all';
  const query = (document.getElementById('invoiceSearch')?.value || '').toLowerCase();
  document.querySelectorAll('[data-kind][data-search]').forEach(row => {
    const matchesFilter = filter === 'all' || row.dataset.kind === filter;
    const matchesQuery = row.dataset.search.toLowerCase().includes(query);
    row.style.display = matchesFilter && matchesQuery ? '' : 'none';
  });
}

document.querySelectorAll('.filter').forEach(button => button.addEventListener('click', () => {
  document.querySelector('.filter.active')?.classList.remove('active');
  button.classList.add('active');
  filterInvoices();
}));
document.getElementById('invoiceSearch')?.addEventListener('input', filterInvoices);
document.addEventListener('keydown', event => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    const search = document.getElementById('globalSearch');
    search?.classList.toggle('hidden');
    search?.focus();
  }
});

function previewInvoiceTotals() {
  const rows = [...document.querySelectorAll('#lineItems .line-item')];
  let subtotal = 0;
  const preview = document.getElementById('previewLines');
  if (preview) preview.replaceChildren();
  rows.forEach(row => {
    const removed = row.querySelector('input[name$="-DELETE"]')?.checked;
    if (removed) return;
    const quantity = Number(row.querySelector('input[name$="-quantity"]')?.value) || 0;
    const price = Number(row.querySelector('input[name$="-unit_price"]')?.value) || 0;
    const amount = Math.round(quantity * price);
    subtotal += amount;
    const description = row.querySelector('input[name$="-description"]')?.value || 'Prestation';
    if (preview && (quantity || price || description)) {
      const item = document.createElement('div');
      item.className = 'preview-line preview-line-item';
      const label = document.createElement('span');
      const total = document.createElement('b');
      label.textContent = description;
      total.textContent = `${moneyFmt(amount)} FCFA`;
      item.append(label, total);
      preview.append(item);
    }
  });
  const enabled = document.querySelector('input[name="vat_enabled"]')?.checked ?? true;
  const rate = Number(document.getElementById('id_vat_rate')?.value) || 0;
  const tax = enabled ? rows.reduce((sum, row) => {
    if (row.querySelector('input[name$="-DELETE"]')?.checked) return sum;
    const quantity = Number(row.querySelector('input[name$="-quantity"]')?.value) || 0;
    const price = Number(row.querySelector('input[name$="-unit_price"]')?.value) || 0;
    return sum + Math.round(Math.round(quantity * price) * rate / 100);
  }, 0) : 0;
  const clientSelect = document.getElementById('id_client');
  const clientPreview = document.getElementById('previewClient');
  if (clientPreview && clientSelect) clientPreview.textContent = clientSelect.selectedOptions[0]?.text || '—';
  const subtotalNode = document.getElementById('subtotal');
  const taxNode = document.getElementById('taxAmount');
  const totalNode = document.getElementById('total');
  if (subtotalNode) subtotalNode.textContent = `${moneyFmt(subtotal)} FCFA`;
  if (taxNode) taxNode.textContent = `${moneyFmt(tax)} FCFA`;
  if (totalNode) totalNode.innerHTML = `${moneyFmt(subtotal + tax)} <small>FCFA</small>`;
}

window.invoicePreview = () => ({ recalculate: previewInvoiceTotals });
window.recalculateInvoicePreview = previewInvoiceTotals;

window.removeInvoiceLine = button => {
  const row = button.closest('.line-item');
  const deleted = row?.querySelector('input[name$="-DELETE"]');
  if (deleted) {
    deleted.checked = true;
    row.hidden = true;
    previewInvoiceTotals();
  }
};

window.toggleInvoicePreview = () => {
  document.getElementById('invoicePreviewPanel')?.classList.toggle('mobile-visible');
};

document.body.addEventListener('htmx:afterSwap', event => {
  if (event.target.id === 'lineItems') {
    const totalForms = document.getElementById('id_lines-TOTAL_FORMS');
    if (totalForms) totalForms.value = String(Number(totalForms.value) + 1);
    previewInvoiceTotals();
  }
});

document.body.addEventListener('client-added', event => {
  const select = document.getElementById('id_client');
  const { id, name } = event.detail || {};
  if (select && id && name) {
    const option = new Option(name, id, true, true);
    select.add(option);
    select.dispatchEvent(new Event('change', { bubbles: true }));
  }
  document.getElementById('quickClientDialog')?.close();
});

document.getElementById('modal')?.addEventListener('click', event => {
  if (event.target.id === 'modal') event.target.classList.add('hidden');
});
