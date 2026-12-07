const program = document.getElementById("program_id");
const dimension = document.getElementById("dimension");
const filterOptions = JSON.parse(document.getElementById("report-filter-options").textContent);

program.addEventListener("change", () => {
    const choices = filterOptions[program.value] || filterOptions[""];
    document.querySelectorAll("[data-report-filter]").forEach(select => {
        const current = select.value.toLowerCase();
        const options = choices[select.name] || [];
        const empty = select.options[0].cloneNode(true);
        empty.selected = true;
        select.replaceChildren(empty, ...options.map(([value, label]) =>
            new Option(label, value, false, value.toLowerCase() === current)
        ));
    });
});

if (dimension) {
    const updateProgramRequirement = () => {
        program.required = !["degree_program", "degree_level"].includes(dimension.value);
        program.options[0].textContent = program.required ? "Select a program" : "All programs";
    };
    dimension.addEventListener("change", updateProgramRequirement);
    updateProgramRequirement();
}
