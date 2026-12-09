# Traffic Noise Digital Twin for Brno

Course project for Simulation and Modelling (PEF MENDELU).

The project builds a digital twin of important streets in Brno in Azure Digital Twins. It uses the city's open traffic data to estimate road noise for every hour of the day, and to find when and where the noise exceeds the legal limit. It can also test measures such as a lower speed limit or diverted trucks.

The project proposal is in [docs/proposal/ms_project_proposal.md](docs/proposal/ms_project_proposal.md).

## Demo: the twin view

![The twin view with the combined measure (30 km/h at night and half of the trucks diverted), Koliště selected](docs/figures/twin_view_demo.png)

The twin view is one web page with a map of Brno. Every busy street is coloured by the noise at its nearest houses. The controls are in three rows:

1. **Time.** Play a day or a week hour by hour, or drag the slider. Working days, Saturdays and Sundays have their own traffic.
2. **Map.** Choose what the colours show: the noise in the chosen hour, the day or night level, the whole-day level (Lden), the streets over the limit, how sure the model is (chance of being over the limit), or the change a measure makes. A short note under the menu explains the chosen view.
3. **Measure.** Pick a ready-made measure, or set your own: a lower speed limit all day or only at night, fewer trucks and buses, a quieter road surface, or less traffic. The page recalculates every street in the browser. *Back to today* resets everything.

Click a street to see its noise through the day, today and with the measure, together with its traffic and the official noise map value. The two boxes on the right count the streets and buildings over the limit.

To run it:

```
uv sync
uv run enc-ms-project run     # downloads the open data the first time (~5 min), then simulates (~3 min)
```

Then open `out/report.html` in a browser (it needs internet for the map tiles). A link can open a given view directly, for example `out/report.html#preset=combined&metric=over&seg=seg1406` opens the view in the picture.

## How it works

1. **Traffic (input).** Take the available traffic data and calculate the missing values, giving the traffic on each street for every hour.
2. **Noise (the point).** Make the best possible estimate of the noise level that the traffic generates on each street, hour by hour.
3. **Display.** Show the noise in the digital twin, together with where and when it exceeds the legal limit.

## Data sources

All data comes from the City of Brno open data portal, [data.brno.cz](https://data.brno.cz), except the OpenStreetMap roads and buildings. The report uses the data downloaded on 3 December 2026.

### Average daily traffic per street ("Intenzita dopravy")

Published by Brněnské komunikace (BKOM). It covers about 10,750 street segments across Brno, as line geometry in WGS 84.

| Field | Meaning |
|---|---|
| `car_24`, `car_25` | Motor vehicles per 24 hours, in thousands, for 2024 and 2025 |
| `truc_24`, `truc_25` | Share of trucks and buses, in % |

- Dataset page: <https://data.brno.cz/content/f5f0b2cf68c349e1a865b704b686fd9c/about>
- 2024+ layer: <https://services6.arcgis.com/fUWVlHWZNxUvTUh8/arcgis/rest/services/intenzita_dopravy_pentlogram_2024/FeatureServer>
- Older layer with yearly values for 2010–2023: <https://services6.arcgis.com/fUWVlHWZNxUvTUh8/arcgis/rest/services/intenzita_dopravy_pentlogramy/FeatureServer>

These are yearly averages rounded to whole thousands, not hourly data.

### Hourly traffic sensors ("Dopravní senzory Brno")

The city publishes a ZIP of CSV files with hourly counts. The package also includes `lokality.csv` (locations), `senzory.csv` (sensors), `soubory.csv` (files and time ranges) and `datovy_slovnik.csv` (column descriptions). Times are in Europe/Prague.

- Current year: <https://data.brno.cz/content/06c50cdcd35644f49496168df4badd7b/about>
- Previous years: <https://data.brno.cz/content/b3bd49f307864497962634c6d936006a/about>

Most of these sensors count pedestrians and cyclists. The locations that count motor vehicles (2026 data) are:

| Location | Vehicle types | Avg. per day | Data available |
|---|---|---|---|
| Nádražní 2 | passenger cars | ~3,570 | Jan–Nov 2026 |
| Milady Horákové | total passes | ~7,360 | Jan–Nov 2026 |
| Mlýnské nábřeží | cars, vans, trucks, buses | ~1,650 | Jan–Nov 2026 |
| Hradiska | cars, vans, trucks, buses | ~1,080 | Jan–May 2026, no coordinates |

### Official noise map ("Úroveň hluku 2022")

Strategic noise map from a Ministry of Health survey (2022, older version from 2017). It consists of polygons in 5 dB bands of the long-term indicator Lden (day–evening–night), updated every 5 years. No hourly noise measurements are published. The project uses this map to check its daily-average estimates.

- Dataset page: <https://data.brno.cz/content/a5ad8e597ff64bfb8a0d794e78c10512/about>
- Layer: <https://gis.brno.cz/ags1/rest/services/ODAE/ODAE_uroven_hluku_2022/FeatureServer>
- Map app: <https://mestobrno.maps.arcgis.com/apps/instant/basic/index.html?appid=3f1d2980e1b941e5b83eebc0107afeac>

## Known limitations

- The sensor counts are lower than the daily traffic of the same roads, so a camera probably covers only some lanes. The sensors are therefore used for the shape of the day, not for the total volume.
- Hourly vehicle sensors exist only at a few points. Every other street relies on its yearly average plus a borrowed hourly pattern.
- The noise model is simplified (no reflections, wind or detailed propagation), so results are estimates, not certified measurements.
- The legal limit is NV 272/2011 Sb. (68/58 dB for roads before 2001; 60/50 dB reported as sensitivity).
- The sensors are cameras that undercount in darkness, so the night share of traffic comes from the RLS-90 reference.

## Usage

```
uv sync                      # Python 3.14, numpy, shapely, matplotlib, mystmd
uv run enc-ms-project fetch  # download all open data into data/ (once, ~5 min)
uv run enc-ms-project run    # simulate (~3 min) and write all outputs
uv run enc-ms-project run --cache   # re-write outputs from the last run (out/state.pkl)
uv run pytest
uvx ruff check                        # lint (settings in pyproject.toml)
cd docs && uv run myst build --html   # report site; --pdf needs the typst CLI
```

## Code layout

| Module | What it does |
|---|---|
| `sources/` | download and parse the open data (traffic census, sensors, noise map, OpenStreetMap); cached in `data/` |
| `streets.py` | match each census segment to OpenStreetMap: name, road class, speed limit, surface |
| `buildings.py` | first-row buildings by ray casting, facade distance of each segment |
| `traffic.py` | shape of the day from the sensors (daylight hours only, night share from RLS-90) |
| `noise.py` | RLS-90 emission, distance, energy averages, shielding by buildings |
| `propagation.py` | noise at any point from all nearby segments (validation, rear facades) |
| `simulate.py` | hourly levels for the current state and the measures, Monte Carlo uncertainty |
| `validate.py` | comparison with the official noise map 2022 |
| `pipeline.py` | runs all of the above and returns the model state |
| `twin.py` | DTDL models, twin graph and Azure Digital Twins import files |
| `report.py` | the twin view (`out/report.html`): fills the page template with the model data |
| `twin_view/` | the page template: `page.html`, `style.css` and `app.js` (map, controls, the model in JavaScript) |
| `figures.py` | the figures and tables used by the report in `docs/` |
| `cli.py`, `config.py` | command line; paths, limits and model settings |

The method, results and limitations are described in the report (`docs/`). Additional data: OpenStreetMap roads and buildings (ODbL) via the Overpass API.
