const DISTRICT_ORDER = ["Wels", "Wels-Land", "Grieskirchen"];
export const OTHER_DISTRICT = "Andere";

function districtRank(district) {
  const index = DISTRICT_ORDER.indexOf(district);
  return index === -1 ? DISTRICT_ORDER.length : index;
}

export function areaOptions(flats) {
  const districts = new Map();
  for (const flat of flats) {
    if (!flat.active || !flat.primary.place) continue;
    const district = flat.primary.district || OTHER_DISTRICT;
    const places = districts.get(district) || new Map();
    places.set(flat.primary.place, (places.get(flat.primary.place) || 0) + 1);
    districts.set(district, places);
  }
  return [...districts.entries()]
    .sort(([first], [second]) => districtRank(first) - districtRank(second) || first.localeCompare(second, "de"))
    .map(([district, places]) => ({
      district,
      count: [...places.values()].reduce((sum, count) => sum + count, 0),
      places: [...places.entries()]
        .sort(([first], [second]) => first.localeCompare(second, "de"))
        .map(([name, count]) => ({ name, count })),
    }));
}

export function visiblePlaces(options, districts) {
  return options
    .filter((option) => !districts.length || districts.includes(option.district))
    .flatMap((option) => option.places.map((place) => place.name));
}
