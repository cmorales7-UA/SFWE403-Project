const feedback = document.getElementById("authorization-feedback");
document.querySelectorAll("[data-approve-account]").forEach(button => {
    button.addEventListener("click", async () => {
        if (!window.confirm("Authorize this account to log in?")) return;
        button.disabled = true;
        feedback.textContent = "";
        try {
            const response = await fetch(`/api/users/${button.dataset.approveAccount}/approve`, {
                method: "POST",
                credentials: "same-origin",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({approve: true})
            });
            const result = await response.json();
            if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Unable to authorize account.");
            window.location.reload();
        } catch (error) {
            feedback.textContent = error.message;
            button.disabled = false;
        }
    });
});
