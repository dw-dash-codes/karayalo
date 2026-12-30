// Lets people share a rough location, either from the browser or by tapping a map.
// Points are rounded here as well as on the server, so the exact place is never sent.
const round = (degrees) => degrees.toFixed(2);

const findMe = () =>
  new Promise((found, failed) => {
    if (!navigator.geolocation) return failed();
    navigator.geolocation.getCurrentPosition(({ coords }) => found(coords), failed, {
      timeout: 10000,
      maximumAge: 600000,
    });
  });

// Search page: measure distances from here.
for (const form of document.querySelectorAll("[data-locate]")) {
  const button = form.querySelector("button");
  const status = form.querySelector("[role=status]");
  button.hidden = false;
  button.addEventListener("click", async (event) => {
    event.preventDefault();
    try {
      const { latitude, longitude } = await findMe();
      form.elements.latitude.value = round(latitude);
      form.elements.longitude.value = round(longitude);
      form.submit();
    } catch {
      status.textContent = status.dataset.failed;
    }
  });
}

// Item form: choose a point for the item.
for (const place of document.querySelectorAll("[data-place]")) {
  const { latitude, longitude } = place.form.elements;
  const box = place.querySelector("[data-map]");
  const status = place.querySelector("[data-place-status]");
  const say = (name) => (status.textContent = status.dataset[name]);
  let map, marker, library;

  place.querySelector("[data-place-buttons]").hidden = false;
  if (latitude.value) say("set");

  const show = () => {
    if (!map || !latitude.value) return;
    const point = [Number(longitude.value), Number(latitude.value)];
    marker ??= new library.Marker({ color: "#17213a" });
    marker.setLngLat(point).addTo(map);
    map.easeTo({ center: point });
  };

  const choose = (lat, lng) => {
    latitude.value = round(lat);
    longitude.value = round(lng);
    say("set");
    show();
  };

  place.querySelector("[data-locate-me]").addEventListener("click", async () => {
    try {
      const { latitude: lat, longitude: lng } = await findMe();
      choose(lat, lng);
    } catch {
      say("failed");
    }
  });

  place.querySelector("[data-open-map]").addEventListener("click", async (event) => {
    event.currentTarget.hidden = true;
    box.hidden = false;
    try {
      library = await import(place.dataset.mapScript);
      library.setWorkerUrl(new URL(place.dataset.mapWorker, location.href).href);
      map = new library.Map({
        container: box,
        style: "https://tiles.openfreemap.org/styles/positron",
        center: latitude.value
          ? [longitude.value, latitude.value].map(Number)
          : place.dataset.centre.split(",").map(Number),
        zoom: 11,
        cooperativeGestures: true,
      });
      map.addControl(new library.NavigationControl({ showCompass: false }));
      map.on("click", ({ lngLat }) => choose(lngLat.lat, lngLat.lng));
      if (!latitude.value) say("tap");
      show();
    } catch {
      box.hidden = true;
      say("mapFailed");
    }
  });
}
