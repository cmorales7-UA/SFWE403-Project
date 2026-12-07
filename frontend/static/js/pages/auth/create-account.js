const form = document.querySelector(".account-form");
const feedback = document.getElementById("registration-feedback");
form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    const fields = Object.fromEntries(new FormData(form));
    fields.phone = fields.phone_number;
    fields.email = fields.email_address;
    delete fields.phone_number;
    delete fields.email_address;
    button.disabled = true;
    feedback.textContent = "";
    try {
        const response = await fetch("/api/users", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(fields)
        });
        const result = await response.json();
        if (!response.ok) {
            const detail = result.detail;
            throw new Error(typeof detail === "string" ? detail :
                Array.isArray(detail) ? detail.map(item => item.msg).join("; ") : "Unable to create account.");
        }
        form.reset();
        feedback.textContent = "Account created. Wait for authorization before logging in.";
    } catch (error) {
        feedback.textContent = error.message;
    } finally {
        button.disabled = false;
    }
});
