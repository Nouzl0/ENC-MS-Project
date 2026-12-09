(digital-twin)=
# Digital twin

The twin stores the streets, sensors and buildings of the model together with their simulated state.
It is built for Azure Digital Twins (ADT), Microsoft's cloud platform for digital twins
{cite:p}`adt`.

## Models

In ADT, each kind of object is described by a model written in the Digital Twins Definition Language
(DTDL). The project defines six models (@fig-dtdl). They are based on
Microsoft's example models for smart cities. A road segment holds its inputs, such as traffic,
share of trucks, speed limit and facade distance. It also holds its results: hourly and daily
levels, whether it exceeds the limit, and the Monte Carlo probability. The segment and the sensor also
declare live data fields, so real sensor counts could be connected later.

## Twin graph

The models are filled with real objects and linked into a twin graph. The city contains streets, a
street has segments, a sensor observes a segment, and each segment is linked to the buildings along
it. The graph has about 12,000 twins. The project exports it as files that ADT can import in one step.

In ADT, the twin answers questions with a query language similar to SQL. This query lists the
uncertain segments with homes along them, which are the places worth measuring:

```sql
SELECT T.streetName, T.probExceed FROM DIGITALTWINS T
WHERE IS_OF_MODEL(T, 'dtmi:encms:brno:RoadSegment;1')
  AND T.exceedanceClass = 'possible' AND T.hasFacade = true
```

```{figure} figures/generated/dtdl_models.png
:label: fig-dtdl
:width: 80%
The six DTDL models with their main properties and relationships.
```

## Twin view

ADT stores and queries the twin, but it does not draw maps. For this, the project adds a **twin
view**: one web page with a map of Brno (@fig-twin-view). In it, the reader can:

* play a day or a week hour by hour and watch the noise change;
* show the day level, the night level, the exceedances or the Monte Carlo probabilities;
* click a street to see its noise through the day;
* try their own measure with controls for speed, night speed, trucks, road surface and traffic
  volume. The page recalculates all segments in a moment.

```{figure} figures/twin_view_crop.png
:label: fig-twin-view
The twin view at Koliště with the combined measure. Red: still over the limit.
```
