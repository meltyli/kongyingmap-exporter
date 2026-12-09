# kongyingmap-exporter
export kongying tavern map data to teyvat gps (since they won't do it)

Reads the marked items saved by the Kong Ying Tavern desktop map (空荧酒馆 Map)
and writes a file you can import on [Teyvat GPS](https://www.teyvatgps.com/map).

## Use

1. Run `python3 kongying_export.py` (Python 3.8+, no packages needed).
   It finds the map's data folder on its own (Windows, or a Wine/Lutris prefix under `~/Games`);
   otherwise pass `--dir .../AppData/LocalLow/空荧酒馆/Map/Resources`.
2. On Teyvat GPS open **Transfer → HoYoLAB**, and paste the contents of `teyvatgps-import.json`
   where it asks for the HoYoLAB response.

## How it works

Teyvat GPS stores progress as HoYoLAB point ids; Kong Ying has its own ids and no mapping between them.
So the script:

- places each Kong Ying marker on the HoYoLAB map with a fixed scale and offset per map
  (Teyvat, Enkanomiya, The Chasm, Sea of Bygone Eras, Ancient Sacred Mountain, Frost Moon, Temple of Space),
  then nudges each region by its median offset to the nearest HoYoLAB points;
- learns which HoYoLAB marker types each Kong Ying item corresponds to;
- pairs markers one-to-one with the closest HoYoLAB point of a matching type, within 10 map units.

Limits: the two maps were placed by hand, so roughly 1.5% of pairs may be wrong, and
points Teyvat GPS does not have (event maps such as Simulanka, notes, some chest-related markers) are skipped.
The script prints how many were skipped and why.

`python3 test_match.py` checks the pairing logic.
