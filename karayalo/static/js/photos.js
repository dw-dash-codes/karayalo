// Makes photos smaller before upload, which saves time and mobile data.
// Without this script the original files are sent, and the server still checks them.
const LONGEST_SIDE = 1600;

async function shrink(file) {
  if (!/^image\/(jpeg|png|webp|heic|heif)$/.test(file.type)) return file;
  try {
    const picture = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, LONGEST_SIDE / Math.max(picture.width, picture.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(picture.width * scale);
    canvas.height = Math.round(picture.height * scale);
    const context = canvas.getContext("2d");
    context.fillStyle = "white";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(picture, 0, 0, canvas.width, canvas.height);
    picture.close();
    const blob = await new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.88));
    if (!blob || (blob.size >= file.size && file.type === "image/jpeg")) return file;
    return new File([blob], file.name.replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" });
  } catch {
    return file; // The server explains what is wrong with it.
  }
}

for (const input of document.querySelectorAll("input[data-shrink]")) {
  let ready = Promise.resolve();
  input.addEventListener("change", () => {
    const chosen = [...input.files];
    ready = Promise.all(chosen.map(shrink)).then((files) => {
      const list = new DataTransfer();
      files.forEach((file) => list.items.add(file));
      input.files = list.files;
    });
  });
  input.form.addEventListener("submit", async (event) => {
    if (input.form.dataset.sending || !input.files.length) return;
    event.preventDefault();
    const button = event.submitter;
    if (button?.dataset.busy) {
      button.textContent = button.dataset.busy;
      button.setAttribute("aria-disabled", "true");
    }
    await ready;
    // Browsers ignore requestSubmit() until this submit event is completely over.
    await new Promise((done) => setTimeout(done));
    input.form.dataset.sending = "yes";
    input.form.requestSubmit(button);
  });
}

// Going back must not leave the form stuck on "Uploading".
addEventListener("pageshow", (event) => {
  if (event.persisted) location.reload();
});
