// The pages work without this file. It adds a few conveniences.

// 1. Days arrive in UTC. Show the day it was where the reader is.
for (const time of document.querySelectorAll("time")) {
  const format = { day: "numeric", month: "short", year: "numeric" };
  time.textContent = new Date(time.dateTime).toLocaleDateString("en-US", format);
}

// 2. "Mark applied" needs a link and a resume. Follow what is in the form right
//    now. Without this script, a draft has to be saved with both first.
const draft = document.querySelector("form[data-draft]");
if (draft) {
  const { apply_url: link, resume_id: resume, apply } = draft.elements;
  const update = () => {
    apply.disabled = !(link.value.trim().toLowerCase().startsWith("https://") && resume.value);
  };
  draft.addEventListener("input", update);
  addEventListener("pageshow", update);
}

// 3. Say that a file will be refused before it is sent. The server checks again.
const upload = document.querySelector(".upload");
if (upload) {
  const { file } = upload.elements;
  const { maxMb } = upload.dataset;
  file.addEventListener("change", () => {
    const [chosen] = file.files;
    let problem = "";
    if (chosen && !/\.(pdf|docx)$/i.test(chosen.name)) problem = "Only .pdf and .docx files are accepted.";
    else if (chosen?.size > maxMb * 1024 * 1024) problem = `The file is larger than ${maxMb} MB.`;
    const help = document.getElementById("file-help");
    help.textContent = problem || `A PDF or DOCX file of up to ${maxMb} MB.`;
    help.className = problem ? "error" : "hint";
    file.toggleAttribute("aria-invalid", Boolean(problem));
    upload.querySelector("button").disabled = Boolean(problem);
  });
}

// 4. A double click would send a form twice. Ignore every submit after the first.
const forms = document.querySelectorAll("form");
for (const form of forms) {
  form.addEventListener("submit", (event) => {
    if (form.dataset.sent) event.preventDefault();
    form.dataset.sent = "yes";
  });
}
// Coming back with the Back button can restore the page as it was left.
addEventListener("pageshow", () => {
  for (const form of forms) delete form.dataset.sent;
});
