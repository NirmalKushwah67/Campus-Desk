function sanitizeTelHref(phone) {
  const cleaned = String(phone || "").replace(/[^0-9+\-() ]/g, "");
  return `tel:${cleaned}`;
}

function buildPopupNode(loc) {
  const wrap = document.createElement("div");
  wrap.appendChild(createEl("strong", { text: loc.name }));
  wrap.appendChild(document.createElement("br"));
  wrap.appendChild(document.createTextNode(loc.building));
  wrap.appendChild(document.createElement("br"));
  wrap.appendChild(document.createTextNode("Phone: "));

  const link = createEl("a", { text: loc.phone });
  link.href = sanitizeTelHref(loc.phone);
  wrap.appendChild(link);

  wrap.appendChild(document.createElement("br"));
  wrap.appendChild(document.createTextNode(`Hours: ${loc.hours}`));
  return wrap;
}

async function initCampusMap() {
  const locations = await apiFetch("/public/locations");
  const deskList = document.getElementById("desk-list");

  const center = locations.length
    ? [locations[0].latitude, locations[0].longitude]
    : [22.6547, 75.8260];

  const map = L.map("campus-map").setView(center, 16);

  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(map);

  const bounds = [];
  deskList.replaceChildren();

  for (const loc of locations) {
    const marker = L.marker([loc.latitude, loc.longitude]).addTo(map);
    marker.bindPopup(buildPopupNode(loc));
    bounds.push([loc.latitude, loc.longitude]);

    const card = createEl("div", { className: "item-card" });
    const title = createEl("h3", { text: loc.name });
    title.style.margin = "0 0 6px";
    card.appendChild(title);

    const bldg = createEl("p", { className: "muted", text: loc.building });
    bldg.style.margin = "0";
    card.appendChild(bldg);

    const phoneP = document.createElement("p");
    phoneP.style.margin = "6px 0";
    phoneP.appendChild(document.createTextNode("Phone: "));
    const phoneLink = createEl("a", { text: loc.phone });
    phoneLink.href = sanitizeTelHref(loc.phone);
    phoneP.appendChild(phoneLink);
    card.appendChild(phoneP);

    const hours = createEl("p", { className: "muted", text: `Hours: ${loc.hours}` });
    hours.style.margin = "0";
    card.appendChild(hours);

    deskList.appendChild(card);
  }

  if (bounds.length > 1) {
    map.fitBounds(bounds, { padding: [30, 30] });
  }
}

initCampusMap();
