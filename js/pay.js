/* GovShield – Pay Bills & Taxes, with money receipts */

/* Styles for the receipt. The same CSS is used on the page and in the downloaded file. */
const RECEIPT_CSS = `
.rcp{font-family:system-ui,"Segoe UI",Arial,sans-serif;max-width:620px;margin:0 auto;background:#fff;color:#0f172a;border:1px solid #cbd5e1;border-radius:14px;overflow:hidden}
.rcp-demo{background:#fef3c7;color:#92400e;font-weight:700;text-align:center;padding:10px 14px;font-size:13px;border-bottom:1px solid #fcd34d}
.rcp-head{background:#0b3450;color:#fff;padding:20px 24px;display:flex;justify-content:space-between;align-items:center;gap:12px}
.rcp-brand{font-weight:800;font-size:18px}
.rcp-title{font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:#7dd3fc}
.rcp-table{width:100%;border-collapse:collapse;font-size:14px}
.rcp-table th,.rcp-table td{padding:11px 24px;text-align:left;border-bottom:1px solid #eef2f7;vertical-align:top}
.rcp-table th{width:42%;color:#475569;font-weight:600;background:#f8fafc}
.rcp-amount{font-size:20px;font-weight:800;color:#0b3450}
.rcp-foot{padding:14px 24px;font-size:12px;color:#64748b;line-height:1.6}
.rcp-actions{display:flex;gap:10px;justify-content:center;flex-wrap:wrap;margin:16px 0}
.rcp-actions button{height:42px;padding:0 18px;border-radius:10px;border:1px solid #0369a1;background:#0369a1;color:#fff;font:inherit;font-weight:600;cursor:pointer}
.rcp-actions button.rcp-ghost{background:#fff;color:#0369a1}
@media print{
  body *{visibility:hidden!important}
  #receiptView,#receiptView *{visibility:visible!important}
  #receiptView{position:absolute;left:0;top:0;width:100%;margin:0;padding:0}
  .rcp-actions{display:none!important}
}`;

function ensureReceiptStyle() {
    if (document.getElementById("receiptStyle")) return;
    const style = document.createElement("style");
    style.id = "receiptStyle";
    style.textContent = RECEIPT_CSS;
    document.head.appendChild(style);
}

function receiptRow(label, value) {
    return "<tr><th>" + escapeHtml(label) + "</th><td>" + escapeHtml(value) + "</td></tr>";
}

/* The receipt itself: the same markup on the page and in the downloaded file. */
function receiptBody(r) {
    return '<div class="rcp">' +
        '<div class="rcp-demo">DEMO RECEIPT · Simulated payment · No real money was transferred</div>' +
        '<div class="rcp-head"><div class="rcp-brand">' + escapeHtml(r.office) + '</div><div class="rcp-title">Money Receipt</div></div>' +
        '<table class="rcp-table">' +
        receiptRow("Receipt no.", r.receiptNo) +
        receiptRow("Date and time", r.date) +
        receiptRow("Payer name", r.payerName) +
        receiptRow("NID (masked)", r.payerNid) +
        receiptRow("Payment for", r.type) +
        receiptRow("Reference no.", r.reference) +
        receiptRow("Method", r.method) +
        receiptRow("Status", r.status) +
        '<tr><th>Amount</th><td class="rcp-amount">' + escapeHtml(formatMoney(r.amount)) + '</td></tr>' +
        '</table>' +
        '<div class="rcp-foot">This is a computer-generated receipt from a fictional demo portal. ' +
        'It is not an official government receipt and does not prove a payment to any public office.</div>' +
        '</div>';
}

async function showReceipt(id) {
    const view = document.getElementById("receiptView");
    view.hidden = false;
    view.innerHTML = '<div class="pf-msg">Loading receipt...</div>';
    try {
        const r = await api.getReceipt(id);
        view.innerHTML = receiptBody(r) +
            '<div class="rcp-actions">' +
            '<button type="button" data-receipt-action="print">Print</button>' +
            '<button type="button" data-receipt-action="download" data-receipt-no="' + escapeHtml(r.receiptNo) + '">Download</button>' +
            '<button type="button" class="rcp-ghost" data-receipt-action="close">Close</button>' +
            '</div>';
        view.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
        view.innerHTML = '<div class="pf-msg" style="color:#b91c1c">' + escapeHtml(error.message) + '</div>';
    }
}

async function downloadReceipt(id) {
    try {
        const r = await api.getReceipt(id);
        const html = '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">' +
            '<meta name="viewport" content="width=device-width, initial-scale=1">' +
            '<title>Money receipt ' + escapeHtml(r.receiptNo) + '</title><style>' + RECEIPT_CSS + '</style></head>' +
            '<body style="background:#f1f5f9;padding:24px;margin:0">' + receiptBody(r) + '</body></html>';
        saveHtmlFile("money-receipt-" + r.receiptNo + ".html", html);
    } catch (error) {
        alert(error.message);
    }
}

/* Saves an HTML page to the computer (used for receipts and invoices). */
function saveHtmlFile(fileName, html) {
    const url = URL.createObjectURL(new Blob([html], { type: "text/html;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
}

/* The invoice for a paid application: the same look as a receipt, with the application details. */
function invoiceBody(r) {
    return '<div class="rcp">' +
        '<div class="rcp-demo">DEMO INVOICE · Simulated payment · No real money was transferred</div>' +
        '<div class="rcp-head"><div class="rcp-brand">' + escapeHtml(r.office) + '</div><div class="rcp-title">Invoice</div></div>' +
        '<table class="rcp-table">' +
        receiptRow("Invoice no.", r.invoiceNo) +
        receiptRow("Date and time", r.date) +
        receiptRow("Application ID", r.applicationId) +
        receiptRow("Service", r.service) +
        receiptRow("Applicant name", r.applicantName) +
        receiptRow("NID (masked)", r.nidMasked) +
        receiptRow("Item", r.item) +
        receiptRow("Payment method", r.method) +
        receiptRow("Transaction ID", r.transactionId) +
        receiptRow("Status", r.status) +
        '<tr><th>Amount</th><td class="rcp-amount">' + escapeHtml(formatMoney(r.amount)) + '</td></tr>' +
        '</table>' +
        '<div class="rcp-foot">This is a computer-generated invoice from a fictional demo portal. ' +
        'It is not an official government invoice.</div>' +
        '</div>';
}

/* Downloads the invoice of one of the citizen's paid applications as an HTML file. */
async function downloadInvoice(applicationId) {
    try {
        const r = await apiRequest("/api/applications/" + encodeURIComponent(applicationId) + "/invoice");
        const html = '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">' +
            '<meta name="viewport" content="width=device-width, initial-scale=1">' +
            '<title>Invoice ' + escapeHtml(r.invoiceNo) + '</title><style>' + RECEIPT_CSS + '</style></head>' +
            '<body style="background:#f1f5f9;padding:24px;margin:0">' + invoiceBody(r) + '</body></html>';
        saveHtmlFile("invoice-" + r.invoiceNo + ".html", html);
    } catch (error) {
        alert(error.message);
    }
}

async function loadPayments() {
    const body = document.getElementById("payHistory");
    try {
        const payments = await api.listPayments();
        body.innerHTML = payments.length ? payments.map(function (p) {
            return "<tr><td>" + escapeHtml(p.id) + "</td><td>" + escapeHtml(p.type) + "</td><td>" +
                escapeHtml(formatMoney(p.amount)) + "</td><td>" + escapeHtml(p.method) + "</td><td>" +
                statusBadge(p.status) + '</td><td><button type="button" class="pf-small-btn" data-receipt="' +
                escapeHtml(p.id) + '">Receipt</button></td></tr>';
        }).join("") : emptyRow(6, "No payments yet.");
    } catch (error) {
        body.innerHTML = emptyRow(6, error.message);
    }
}

onPageShow("pay", function () {
    ensureReceiptStyle();
    const result = document.getElementById("payResult");
    if (result) result.style.display = "none";
    const view = document.getElementById("receiptView");
    if (view) { view.hidden = true; view.innerHTML = ""; }
    showFormMessage("payNowBtn", "", true);
    loadPayments();
});

document.addEventListener("DOMContentLoaded", function () {
    const button = document.querySelector('#pay button[onclick="makePayment()"]');
    if (button) button.id = "payNowBtn";
});

/* One listener for every Receipt button (history rows, the success message and the receipt itself). */
document.addEventListener("click", function (event) {
    const open = event.target.closest("[data-receipt]");
    if (open) return showReceipt(open.getAttribute("data-receipt"));
    const action = event.target.closest("[data-receipt-action]");
    if (!action) return;
    const kind = action.getAttribute("data-receipt-action");
    if (kind === "print") window.print();
    if (kind === "download") downloadReceipt(action.getAttribute("data-receipt-no"));
    if (kind === "close") { const view = document.getElementById("receiptView"); view.hidden = true; view.innerHTML = ""; }
});

async function makePayment() {
    const button = document.getElementById("payNowBtn");
    const methodInput = document.querySelector('input[name="payMethod"]:checked');
    const data = {
        type: document.getElementById("payType").value.trim(),
        reference: document.getElementById("payRef").value.trim(),
        amount: document.getElementById("payAmount").value.trim(),
        method: methodInput ? methodInput.value : ""
    };
    const result = document.getElementById("payResult");
    result.style.display = "none";

    if (!data.type) return showFormMessage("payNowBtn", "Please select a payment type.", false);
    if (!/^[A-Za-z0-9-]{6,20}$/.test(data.reference)) return showFormMessage("payNowBtn", "Reference number must be 6-20 letters, numbers or hyphens.", false);
    if (!/^\d+(\.\d{1,2})?$/.test(data.amount) || Number(data.amount) < 1 || Number(data.amount) > 1000000) {
        return showFormMessage("payNowBtn", "Enter an amount between 1 and 1,000,000 (max 2 decimals).", false);
    }
    if (!data.method) return showFormMessage("payNowBtn", "Please select a payment method.", false);

    button.disabled = true;
    button.textContent = "Processing...";
    try {
        const pay = await api.createPayment(data);
        showFormMessage("payNowBtn", "", true);
        result.innerHTML = "<strong>Payment successful (demo)</strong><br>Transaction ID: " + escapeHtml(pay.id) +
            "<br>Type: " + escapeHtml(pay.type) + "<br>Amount: " + escapeHtml(formatMoney(pay.amount)) +
            "<br>Method: " + escapeHtml(pay.method) +
            '<div style="margin-top:10px"><button type="button" class="pf-small-btn" data-receipt="' + escapeHtml(pay.id) + '">View money receipt</button></div>';
        result.style.display = "block";
        document.getElementById("payRef").value = "";
        document.getElementById("payAmount").value = "";
        loadPayments();
    } catch (error) {
        const details = Object.values(error.fieldErrors || {}).join(" ");
        showFormMessage("payNowBtn", details || error.message, false);
    } finally {
        button.disabled = false;
        button.textContent = "Pay Now";
    }
}
