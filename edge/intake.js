$("intake").onsubmit = async (ev) => {
  ev.preventDefault();
  const button = ev.submitter;
  button.disabled = true;
  try {
    await api("places", "POST", Object.fromEntries(new FormData(ev.target)));
    ev.target.reset();
    $("intakeStatus").textContent =
      "Saved. Check the source in Review to publish this place.";
    await coverage();
  } catch (err) {
    $("intakeStatus").textContent = err.message;
  } finally {
    button.disabled = false;
  }
};
async function decisions() {
  const dump = await api("export");
  const list = dump.places.filter(
    (e) => e.attributes.review !== "needs_review",
  );
  $("previous").innerHTML =
    list
      .map(
        (e) =>
          '<div class="between"><span>' +
          esc(e.canonical_name) +
          " · " +
          esc(human(e.attributes.review)) +
          '</span><button data-reopen="' +
          esc(e.attributes.profile_claim_id) +
          '">Reopen</button></div>',
      )
      .join("") || empty("No decisions yet.");
}
$("previous").onclick = async (ev) => {
  const id = ev.target.dataset.reopen;
  if (!id) return;
  try {
    await api("claims/" + id + "/review", "PATCH", { status: "needs_review" });
    await Promise.all([review(), coverage()]);
  } catch (err) {
    notify(err.message);
  }
};
