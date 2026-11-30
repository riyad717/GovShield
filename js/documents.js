/* GovShield – Official Documents
   Every application becomes a document. It can be downloaded once it is Approved. */

let documentList = [];

function downloadCounterKey() {
    return "govshield_downloads_" + (currentGovShieldUser ? currentGovShieldUser.nid : "guest");
}

function getDownloadCount() {
    try { return parseInt(localStorage.getItem(downloadCounterKey()) || "0", 10) || 0; } catch (e) { return 0; }
}

function addDownloadCount() {
    try { localStorage.setItem(downloadCounterKey(), String(getDownloadCount() + 1)); } catch (e) { /* storage blocked */ }
}

async function loadDocuments() {
    const body = document.getElementById("docBody");
    try {
        const apps = await api.listApplications();
        documentList = apps.map(function (a) {
            return { name: a.service, reference: a.id, date: a.date, holder: a.name, nid: a.nid,
                     available: a.status === "Approved", status: a.status, paid: Boolean(a.paid) };
        });
        renderDocuments();
    } catch (error) {
        body.innerHTML = emptyRow(5, error.message);
    }
}

function renderDocuments() {
    const search = document.getElementById("docSearch").value.trim().toLowerCase();
    const available = documentList.filter(function (d) { return d.available; });
    document.getElementById("docTotal").textContent = documentList.length;
    document.getElementById("docAvailable").textContent = available.length;
    document.getElementById("docDownloads").textContent = getDownloadCount();
    document.getElementById("docLatest").textContent = available.length
        ? available.map(function (d) { return d.date; }).sort().pop() : "-";

    const rows = documentList.filter(function (d) {
        return !search || (d.name + " " + d.reference).toLowerCase().includes(search);
    });
    document.getElementById("docBody").innerHTML = rows.length ? rows.map(function (d) {
        const docAction = d.available
            ? '<button class="btn btn-success btn-sm" data-doc="' + escapeHtml(d.reference) + '">Download</button>'
            : '<span style="color:#64748b;font-size:13px;">Available after approval</span>';
        const invoiceAction = d.paid
            ? ' <button class="btn btn-primary btn-sm" data-invoice="' + escapeHtml(d.reference) + '">Invoice</button>'
            : "";
        const action = docAction + invoiceAction;
        return "<tr><td>" + escapeHtml(d.name) + "</td><td>" + escapeHtml(d.reference) + "</td><td>" +
            escapeHtml(d.date) + "</td><td>" + statusBadge(d.available ? "Available" : d.status) +
            "</td><td>" + action + "</td></tr>";
    }).join("") : emptyRow(5, documentList.length ? "No documents match your search." : "No documents yet. Apply for a service first.");
}

/* Downloads the approved document as a PDF file made by the server. */
async function downloadDocument(reference) {
    const d = documentList.find(function (x) { return x.reference === reference && x.available; });
    if (!d) { alert("This document is not available yet."); return; }
    try {
        await apiDownload("/api/applications/" + encodeURIComponent(d.reference) + "/document.pdf", "approved-" + d.reference + ".pdf");
    } catch (error) {
        alert(error.message);
        return;
    }

    addDownloadCount();
    apiRequest("/api/activity", { method: "POST", body: { action: "Document", detail: d.reference + " - " + d.name } }).catch(function () {});
    renderDocuments();
}

onPageShow("documents", loadDocuments);

document.addEventListener("DOMContentLoaded", function () {
    document.getElementById("docSearch").addEventListener("input", renderDocuments);
    document.getElementById("docBody").addEventListener("click", function (event) {
        const button = event.target.closest("[data-doc]");
        if (button) downloadDocument(button.dataset.doc);
        const invoice = event.target.closest("[data-invoice]");
        if (invoice) downloadInvoice(invoice.dataset.invoice);
    });
});
