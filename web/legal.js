// Shows one draft legal text (docs/legal) as plain text. ?doc=terms or ?doc=privacy.
const names = { terms: "Terms of service (draft)", privacy: "Privacy policy (draft)", notices: "Licenses and third-party notices" };
const asked = new URLSearchParams(window.location.search).get("doc");
const doc = asked in names ? asked : "terms";
document.getElementById("legal-title").textContent = names[doc];
document.title = `Jobbot3000 ${names[doc]}`;
fetch(`/api/v1/legal/${doc}`)
  .then((response) => (response.ok ? response.text() : Promise.reject(new Error(response.statusText))))
  .then((text) => {
    document.getElementById("legal-text").textContent = text;
  })
  .catch((error) => {
    document.getElementById("legal-text").textContent = `Could not load the document: ${error.message}`;
  });
