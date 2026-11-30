/* GovShield – Pay Bills & Taxes, with money receipts */

/* Styles for the receipt. The same CSS is used on the page and in the downloaded file. */
const RECEIPT_CSS = `
@keyframes rcpRise{from{opacity:0;transform:translateY(18px) scale(.98)}to{opacity:1;transform:none}}
@keyframes rcpRow{from{opacity:0;transform:translateX(-8px)}to{opacity:1;transform:none}}
@keyframes rcpSheen{0%{background-position:-160% 0}100%{background-position:160% 0}}
.rcp-page{margin:0;min-height:100vh;box-sizing:border-box;padding:40px 16px;font-family:Inter,"Segoe UI",system-ui,Arial,sans-serif;background:radial-gradient(900px 480px at 0% -10%,#bae6fd55,transparent 60%),radial-gradient(800px 420px at 100% 0%,#c7d2fe55,transparent 60%),#f1f6fb}
.rcp{position:relative;max-width:640px;margin:0 auto;background:#fff;color:#0f172a;border-radius:24px;overflow:hidden;font-family:Inter,"Segoe UI",system-ui,Arial,sans-serif;border:1px solid rgba(148,163,184,.28);box-shadow:0 1px 2px rgba(15,23,42,.05),0 30px 60px -24px rgba(8,47,73,.35);animation:rcpRise .7s cubic-bezier(.2,.7,.2,1) both}
.rcp-demo{padding:10px 16px;text-align:center;font-size:12px;font-weight:700;letter-spacing:.05em;color:#854d0e;background:linear-gradient(90deg,#fef3c7,#fde68a,#fef3c7);background-size:200% 100%;animation:rcpSheen 6s linear infinite}
.rcp-head{position:relative;display:flex;justify-content:space-between;align-items:center;gap:12px;padding:26px 28px;color:#fff;background:linear-gradient(135deg,#082f49 0%,#0b4a72 50%,#0369a1 100%);overflow:hidden}
.rcp-head::after{content:"";position:absolute;right:-70px;top:-90px;width:240px;height:240px;border-radius:50%;background:radial-gradient(circle,rgba(125,211,252,.45),transparent 65%);pointer-events:none}
.rcp-brand{position:relative;z-index:1;font-size:19px;font-weight:800;letter-spacing:-.01em}
.rcp-title{position:relative;z-index:1;font-size:11px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:#e0f2fe;padding:7px 14px;border-radius:999px;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.22)}
.rcp-hero{display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap;padding:26px 28px;background:linear-gradient(180deg,#f0f9ff 0%,#ffffff 100%);border-bottom:1px solid #e2e8f0}
.rcp-hero-label{display:block;margin-bottom:6px;font-size:12px;font-weight:600;letter-spacing:.1em;text-transform:uppercase;color:#64748b}
.rcp-hero-amount{display:block;font-size:36px;font-weight:800;letter-spacing:-.02em;color:#0b3450;font-variant-numeric:tabular-nums}
.rcp-stamp{display:inline-flex;align-items:center;gap:8px;padding:8px 16px;border-radius:999px;font-size:13px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#065f46;background:#d1fae5;border:1px solid #6ee7b7;box-shadow:0 8px 18px -10px rgba(5,150,105,.8)}
.rcp-stamp::before{content:"";width:8px;height:8px;border-radius:50%;background:#10b981;box-shadow:0 0 0 4px rgba(16,185,129,.2)}
.rcp-table{width:100%;border-collapse:collapse;font-size:14px}
.rcp-table th,.rcp-table td{padding:14px 28px;text-align:left;vertical-align:middle;border-bottom:1px solid #eef2f7}
.rcp-table th{width:40%;font-size:11.5px;font-weight:600;letter-spacing:.07em;text-transform:uppercase;color:#64748b;background:#fbfdff}
.rcp-table td{font-weight:500;color:#0f172a;word-break:break-word;font-variant-numeric:tabular-nums}
.rcp-table tr{animation:rcpRow .5s ease both}
.rcp-table tr:last-child th,.rcp-table tr:last-child td{border-bottom:none}
.rcp-foot{padding:16px 28px;font-size:12px;line-height:1.7;color:#64748b;background:#f8fafc;border-top:1px solid #eef2f7}
.rcp-actions{display:flex;gap:10px;justify-content:center;flex-wrap:wrap;margin:20px 0 4px}
.rcp-actions button{height:44px;padding:0 22px;border-radius:12px;border:1px solid #0369a1;background:linear-gradient(135deg,#0369a1,#0ea5e9);color:#fff;font:inherit;font-weight:700;cursor:pointer;box-shadow:0 12px 22px -12px rgba(3,105,161,.9);transition:transform .2s ease,box-shadow .2s ease,background .2s ease}
.rcp-actions button:hover{transform:translateY(-2px);box-shadow:0 18px 28px -14px rgba(3,105,161,.95)}
.rcp-actions button:active{transform:translateY(0)}
.rcp-actions button:focus-visible{outline:3px solid #7dd3fc;outline-offset:3px}
.rcp-actions button.rcp-ghost{background:#fff;color:#0369a1;box-shadow:none}
.rcp-actions button.rcp-ghost:hover{background:#f0f9ff}
@media (max-width:560px){.rcp-head,.rcp-hero,.rcp-foot{padding-left:20px;padding-right:20px}.rcp-table th,.rcp-table td{padding:12px 20px}.rcp-table th{width:44%}.rcp-hero-amount{font-size:28px}}
@media (prefers-reduced-motion:reduce){.rcp,.rcp-table tr,.rcp-demo{animation:none!important}}
@media print{
  body *{visibility:hidden!important}
  .rcp,.rcp *{visibility:visible!important}
  .rcp{position:absolute;left:0;top:0;width:100%;max-width:none;margin:0;border:1px solid #cbd5e1;border-radius:0;box-shadow:none;animation:none}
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

/* One layout for receipts and invoices: demo banner, header, total, details and footer. */
function rcpShell(options) {
    const rows = options.rows.map(function (row, i) {
        return '<tr style="animation-delay:' + (80 + i * 60) + 'ms"><th>' + escapeHtml(row[0]) + '</th><td>' +
            escapeHtml(row[1]) + '</td></tr>';
    }).join("");
    return '<div class="rcp">' +
        '<div class="rcp-demo">' + escapeHtml(options.demo) + '</div>' +
        '<div class="rcp-head"><div class="rcp-brand">' + escapeHtml(options.office) + '</div>' +
        '<div class="rcp-title">' + escapeHtml(options.title) + '</div></div>' +
        '<div class="rcp-hero"><div><span class="rcp-hero-label">Total paid</span>' +
        '<strong class="rcp-hero-amount">' + escapeHtml(formatMoney(options.amount)) + '</strong></div>' +
        '<span class="rcp-stamp">' + escapeHtml(options.status) + '</span></div>' +
        '<table class="rcp-table">' + rows + '</table>' +
        '<div class="rcp-foot">' + escapeHtml(options.footer) + '</div>' +
        '</div>';
}

/* The receipt itself: the same markup on the page and in the downloaded file. */
function receiptBody(r) {
    return rcpShell({
        demo: "DEMO RECEIPT · Simulated payment · No real money was transferred",
        office: r.office, title: "Money Receipt", amount: r.amount, status: r.status,
        rows: [["Receipt no.", r.receiptNo], ["Date and time", r.date], ["Payer name", r.payerName],
               ["NID (masked)", r.payerNid], ["Payment for", r.type], ["Reference no.", r.reference],
               ["Method", r.method], ["Status", r.status]],
        footer: "This is a computer-generated receipt from a fictional demo portal. " +
                "It is not an official government receipt and does not prove a payment to any public office."
    });
}

/* The invoice for a paid application, in the same style as the receipt. */
function invoiceBody(r) {
    return rcpShell({
        demo: "DEMO INVOICE · Simulated payment · No real money was transferred",
        office: r.office, title: "Invoice", amount: r.amount, status: r.status,
        rows: [["Invoice no.", r.invoiceNo], ["Date and time", r.date], ["Application ID", r.applicationId],
               ["Service", r.service], ["Applicant name", r.applicantName], ["NID (masked)", r.nidMasked],
               ["Item", r.item], ["Payment method", r.method], ["Transaction ID", r.transactionId],
               ["Status", r.status]],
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
            '<body class="rcp-page">' + receiptBody(r) + '</body></html>';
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

/* Downloads the invoice of one of the citizen's paid applications as an HTML file. */
async function downloadInvoice(applicationId) {
    try {
        const r = await apiRequest("/api/applications/" + encodeURIComponent(applicationId) + "/invoice");
        const html = '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">' +
            '<meta name="viewport" content="width=device-width, initial-scale=1">' +
            '<title>Invoice ' + escapeHtml(r.invoiceNo) + '</title><style>' + RECEIPT_CSS + '</style></head>' +
            '<body class="rcp-page">' + invoiceBody(r) + '</body></html>';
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
