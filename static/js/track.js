// Request page: the "Copy link" button copies the address of this request
const copyLink = document.getElementById("copy-link");

if (navigator.clipboard) {  // only offered where the browser allows copying
  copyLink.hidden = false;
  copyLink.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      toast("Link copied.");
    } catch (error) {
      toast("Couldn't copy. Copy the address from the browser bar instead.");
    }
  });
}
