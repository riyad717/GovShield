/* GovShield – Pay Bills & Taxes, with money receipts (downloads are PDF files made by the server) */

/* Styles for the receipt shown on the page. Plain, document-like layout, the same structure as the PDF. */
const RECEIPT_CSS = `
.rcp-page{margin:0;min-height:100vh;box-sizing:border-box;padding:40px 16px;font-family:Arial,Helvetica,sans-serif;background:#f1f5f9}
.rcp{max-width:640px;margin:0 auto;background:#fff;color:#0f172a;border:1px solid #cbd5e1;border-radius:6px;overflow:hidden;font-family:Arial,Helvetica,sans-serif}
.rcp-demo{padding:9px 16px;text-align:center;font-size:12px;font-weight:700;color:#854d0e;background:#fef3c7}
.rcp-head{display:flex;justify-content:space-between;align-items:flex-end;gap:12px;padding:22px 28px 16px;border-bottom:2px solid #0b3450}
.rcp-brand{font-size:18px;font-weight:700;color:#0b3450}
.rcp-title{margin-top:4px;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#64748b}
.rcp-meta{text-align:right;font-size:13px;font-weight:700;color:#0f172a}
.rcp-meta small{display:block;margin-top:3px;font-size:12px;font-weight:400;color:#64748b}
.rcp-hero{display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap;margin:20px 28px;padding:18px 20px;background:#f1f5f9;border-radius:6px}
.rcp-hero-label{display:block;font-size:11px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#64748b}
.rcp-hero-amount{display:block;margin-top:4px;font-size:26px;font-weight:700;color:#0b3450;font-variant-numeric:tabular-nums}
.rcp-stamp{padding:6px 14px;border:1px solid #6ee7b7;border-radius:999px;background:#d1fae5;font-size:12px;font-weight:700;letter-spacing:.06em;color:#065f46}
.rcp-table{width:calc(100% - 56px);margin:0 28px 20px;border-collapse:collapse;font-size:14px}
.rcp-table th,.rcp-table td{padding:11px 12px;text-align:left;vertical-align:top;border-bottom:1px solid #e2e8f0}
.rcp-table th{width:38%;font-size:11px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:#64748b}
.rcp-table td{font-weight:500;word-break:break-word;font-variant-numeric:tabular-nums}
.rcp-table tr:last-child th,.rcp-table tr:last-child td{border-bottom:none}
.rcp-foot{padding:14px 28px;font-size:12px;line-height:1.6;color:#64748b;border-top:1px solid #e2e8f0}
.rcp-actions{display:flex;gap:10px;justify-content:center;flex-wrap:wrap;margin:20px 0 4px}
.rcp-actions button{height:44px;padding:0 22px;border-radius:8px;border:1px solid #0369a1;background:#0369a1;color:#fff;font:inherit;font-weight:700;cursor:pointer}
.rcp-actions button:hover{background:#075985}
.rcp-actions button:focus-visible{outline:3px solid #7dd3fc;outline-offset:3px}
.rcp-actions button.rcp-ghost{background:#fff;color:#0369a1}
.rcp-actions button.rcp-ghost:hover{background:#f0f9ff}
@media (max-width:560px){.rcp-head,.rcp-hero,.rcp-foot{padding-left:20px;padding-right:20px}.rcp-hero{margin-left:20px;margin-right:20px}.rcp-table{width:calc(100% - 40px);margin-left:20px;margin-right:20px}.rcp-table th,.rcp-table td{padding:9px 8px}.rcp-hero-amount{font-size:22px}}
@media print{
  body *{visibility:hidden!important}
  .rcp,.rcp *{visibility:visible!important}
  .rcp{position:absolute;left:0;top:0;width:100%;max-width:none;margin:0;border:none;border-radius:0}
  .rcp-actions{display:none!important}
  *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
}`;

function ensureReceiptStyle() {
    if (document.getElementById("receiptStyle")) return;
    const style = document.createElement("style");
    style.id = "receiptStyle";
    style.textContent = RECEIPT_CSS;
    document.head.appendChild(style);
}

/* One layout for receipts and invoices: demo notice at the top and bottom, header, total, details and footer. */
function rcpShell(options) {
    const rows = options.rows.map(function (row) {
        return '<tr><th>' + escapeHtml(row[0]) + '</th><td>' + escapeHtml(row[1]) + '</td></tr>';
    }).join("");
    return '<div class="rcp">' +
        '<div class="rcp-demo">' + escapeHtml(options.demo) + '</div>' +
        '<div class="rcp-head"><div><div class="rcp-brand">' + escapeHtml(options.office) + '</div>' +
        '<div class="rcp-title">' + escapeHtml(options.title) + '</div></div>' +
        '<div class="rcp-meta">' + escapeHtml(options.numberLabel) + ': ' + escapeHtml(options.number) +
        '<small>' + escapeHtml(options.date) + '</small></div></div>' +
        '<div class="rcp-hero"><div><span class="rcp-hero-label">Total paid</span>' +
        '<strong class="rcp-hero-amount">' + escapeHtml(formatMoney(options.amount)) + '</strong></div>' +
        '<span class="rcp-stamp">' + escapeHtml(options.status) + '</span></div>' +
        '<table class="rcp-table">' + rows + '</table>' +
        '<div class="rcp-foot">' + escapeHtml(options.footer) + '</div>' +
        '<div class="rcp-demo">' + escapeHtml(options.demo) + '</div>' +
        '</div>';
}

/* The money receipt, the same details as the PDF. */
function receiptBody(r) {
    return rcpShell({
        demo: "DEMO RECEIPT · Simulated payment · No real money was transferred",
        office: r.office, title: "Money Receipt", numberLabel: "Receipt no.", number: r.receiptNo, date: r.date,
        amount: r.amount, status: r.status,
        rows: [["Payer name", r.payerName], ["NID (masked)", r.payerNid], ["Payment for", r.type],
               ["Reference no.", r.reference], ["Method", r.method]],
        footer: "This is a computer-generated receipt from a fictional demo portal. " +
                "It is not an official government receipt and does not prove a payment to any public office."
    });
}

/* The invoice for a paid application, the same details as the PDF. */
function invoiceBody(r) {
    return rcpShell({
        demo: "DEMO INVOICE · Simulated payment · No real money was transferred",
        office: r.office, title: "Invoice", numberLabel: "Invoice no.", number: r.invoiceNo, date: r.date,
        amount: r.amount, status: r.status,
        rows: [["Application ID", r.applicationId], ["Service", r.service], ["Applicant name", r.applicantName],
               ["NID (masked)", r.nidMasked], ["Item", r.item], ["Payment method", r.method],
               ["Transaction ID", r.transactionId]],
        footer: "This is a computer-generated invoice from a fictional demo portal. " +
                "It is not an official government invoice."
    });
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
            '<button type="button" data-receipt-action="download" data-receipt-no="' + escapeHtml(r.receiptNo) + '">Download PDF</button>' +
            '<button type="button" class="rcp-ghost" data-receipt-action="close">Close</button>' +
            '</div>';
        view.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
        view.innerHTML = '<div class="pf-msg" style="color:#b91c1c">' + escapeHtml(error.message) + '</div>';
    }
}

/* Downloads the money receipt as a PDF file. */
async function downloadReceipt(id) {
    try {
        await apiDownload("/api/payments/" + encodeURIComponent(id) + "/receipt.pdf", "money-receipt-" + id + ".pdf");
    } catch (error) {
        alert(error.message);
    }
}

/* Downloads the invoice of one of the citizen's paid applications as a PDF file. */
async function downloadInvoice(applicationId) {
    try {
        await apiDownload("/api/applications/" + encodeURIComponent(applicationId) + "/invoice.pdf", "invoice-" + applicationId + ".pdf");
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
    walletShowBalance("payWalletNote");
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
        method: methodInput ? methodInput.value : "",
        trx: document.getElementById("payTrx").value.trim()
    };
    const result = document.getElementById("payResult");
    result.style.display = "none";

    if (!data.type) return showFormMessage("payNowBtn", "Please select a payment type.", false);
    if (!/^[A-Za-z0-9-]{6,20}$/.test(data.reference)) return showFormMessage("payNowBtn", "Reference number must be 6-20 letters, numbers or hyphens.", false);
    if (!/^\d+(\.\d{1,2})?$/.test(data.amount) || Number(data.amount) < 1 || Number(data.amount) > 1000000) {
        return showFormMessage("payNowBtn", "Enter an amount between 1 and 1,000,000 (max 2 decimals).", false);
    }
    if (!data.method) return showFormMessage("payNowBtn", "Please select a payment method.", false);
    if (PAYMENT_REF_METHODS.indexOf(data.method) !== -1 && !/^[A-Za-z0-9]{10}$/.test(data.trx)) {
        return showFormMessage("payNowBtn", "Get a payment reference first, then type its 10 characters in the box.", false);
    }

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
        document.getElementById("payTrx").value = "";
        document.getElementById("payAmount").value = "";
        loadPayments();
        walletShowBalance("payWalletNote");
    } catch (error) {
        const details = Object.values(error.fieldErrors || {}).join(" ");
        showFormMessage("payNowBtn", details || error.message, false);
    } finally {
        button.disabled = false;
        button.textContent = "Pay Now";
    }
}
