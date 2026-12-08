/* GovShield – small helper for calling the Python backend with the login token. */

async function apiRequest(path, options) {
    options = options || {};
    const headers = Object.assign({}, authHeaders(), options.headers || {});
    let body = options.body;
    if (body && typeof body !== "string") {
        body = JSON.stringify(body);
        headers["Content-Type"] = "application/json";
    }
    let response;
    try {
        response = await fetch(path, { method: options.method || "GET", headers: headers, body: body });
    } catch (e) {
        throw new Error("Cannot reach the server. Make sure `python server.py` is running.");
    }
    let data = {};
    try { data = await response.json(); } catch (e) { /* empty body */ }

    if (response.status === 401) {
        // session expired or server restarted: go back to login
        sessionStorage.removeItem(AUTH_TOKEN_KEY);
        currentGovShieldUser = null;
        showSessionEnded();
        throw new Error(data.error || "Please log in again.");
    }
    if (!response.ok) {
        const error = new Error(data.error || "Request failed.");
        error.fieldErrors = data.errors || {};
        throw error;
    }
    return data;
}

const api = {
    listApplications: function () { return apiRequest("/api/applications"); },
    createApplication: function (data) { return apiRequest("/api/applications", { method: "POST", body: data }); },
    listPayments: function () { return apiRequest("/api/payments"); },
    createPayment: function (data) { return apiRequest("/api/payments", { method: "POST", body: data }); },
    getReceipt: function (id) { return apiRequest("/api/payments/" + encodeURIComponent(id) + "/receipt"); },
    getWallet: function () { return apiRequest("/api/wallet"); },
    topUpWallet: function (data) { return apiRequest("/api/wallet/topup", { method: "POST", body: data }); },
    issuePaymentRef: function (data) { return apiRequest("/api/payment-refs", { method: "POST", body: data }); }
};

/* Downloads a PDF made by the server, with the login token. The server names the file; fallbackName is used otherwise. */
async function apiDownload(path, fallbackName) {
    let response;
    try {
        response = await fetch(path, { headers: authHeaders() });
    } catch (e) {
        throw new Error("Cannot reach the server. Make sure `python server.py` is running.");
    }
    if (response.status === 401) {
        sessionStorage.removeItem(AUTH_TOKEN_KEY);
        currentGovShieldUser = null;
        showSessionEnded();
        throw new Error("Please log in again.");
    }
    if (!response.ok) {
        let data = {};
        try { data = await response.json(); } catch (e) { /* not JSON */ }
        throw new Error(data.error || "The file could not be downloaded.");
    }
    const match = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") || "");
    saveBlobFile(match ? match[1] : fallbackName, await response.blob());
}

/* Saves a file to the computer under the given name. */
function saveBlobFile(fileName, blob) {
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
}

/* Shown on the login page when a saved login is no longer valid (for example after a server wipe). */
function showSessionEnded() {
    sessionStorage.removeItem(AUTH_TOKEN_KEY);
    currentGovShieldUser = null;
    showPage("login");
    const message = document.getElementById("loginMessage");
    if (message) {
        message.style.color = "#b91c1c";
        message.textContent = "Your session has ended. Please log in again.";
    }
}
