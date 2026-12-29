# The public dataset: New York yellow taxi trips

Used by `spark/tlc_demand.py` and `spark/compare_pandas.py`. It is real data, but it is **not** our
app's data. We use it because our app has hundreds of orders and Spark is made for millions of rows.
A taxi trip is close to a delivery: a start zone, a start time, a duration.

## Source

- Publisher: NYC Taxi and Limousine Commission (TLC)
- Page: https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page (checked 29 Dec 2026)
- File used: https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2026-10.parquet (75 MB)
- Zone names: https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv
- New months appear about two months late.

## Terms

- The TLC page names no open-data licence (such as Creative Commons), so we don't claim one.
- The site's [terms of use](https://www.nyc.gov/main/terms-of-use) allow lawful use, say the content
  belongs to the City of New York with all rights reserved, and give it "as is" without warranty.
- TLC says the data was collected by technology companies, and that it makes "no representations as
  to the accuracy of these data".
- So: we name the source, and we **do not** put the files in Git. Everybody downloads their own copy.

## Columns we use

From the [official data dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf)
(5 November 2026). The file has 21 columns; the other 16 (tips, tolls, payment type, ...) are not read.

| Column | Meaning |
|---|---|
| `tpep_pickup_datetime` | When the meter was switched on (New York time) |
| `tpep_dropoff_datetime` | When the meter was switched off |
| `trip_distance` | Miles, from the taximeter |
| `PULocationID` | Taxi zone where the trip started |
| `fare_amount` | Fare from the meter |

## Cleaning rules, and what they removed in October 2026

| A good trip ... | Trips that broke the rule |
|---|---|
| started inside the month | 35 |
| lasted 1 to 180 minutes | 93,502 |
| was longer than 0 and at most 100 miles | 154,038 |
| had a fare above 0 (negative ones are refunds) | 18,260 |
| started in a known zone (1 to 263) | 6,410 |

Trips read: **4,366,094**. Kept: **4,128,063** (94.5%). One trip can break several rules, so the
numbers above add up to more than the 238,031 removed trips.

## Result

103,228 rows, one per zone per hour with at least one trip: `zone_id`, `pickup_hour`, `trips`,
`avg_trip_minutes`, `borough`, `zone`. The busiest zone is Upper East Side South: 194,063 trips,
13.7 minutes on average.

## Spark or pandas?

Same job, same result (the script checks that): read, clean, group, write Parquet. Measured on one
laptop, in Docker with 3 GB of memory and 16 CPU cores, 29 Dec 2026. Every session does the job three
times with each tool.

| Session | pandas, median | Spark, median | Spark, first run | Starting Spark |
|---|---|---|---|---|
| 1 | 1.13 s | 3.19 s | 9.01 s | 5.34 s |
| 2 | 1.10 s | 3.16 s | 8.41 s | 4.92 s |
| 3 | 1.28 s | 3.13 s | 8.75 s | 4.72 s |

**pandas was about 2.5 to 3 times faster, and that is normal here.** The needed columns of one month
fit in memory (pandas peaked at about 1.2 GB), so pandas can simply work on them. Spark first starts
Java, plans the job, cuts it into tasks and moves partial results between them. That extra work pays
off when the data does not fit in one computer's memory, or when many computers share it. For one
month, use pandas. For many years of trips, use Spark: it reads piece by piece, and the same code runs
on a cluster. We did not test that larger case.

Times change with the computer and with what else is running. Earlier sessions, while other programs
were busy, were slower for both tools, and pandas was still faster.

## Run it yourself

Only Docker is needed, no Java. In the repo's main folder, download the two files into a new folder
`tlc-data` **outside** the repo, then (use the full path of your folder):

    docker build -t food-delivery-spark data-engineering/spark
    docker run --rm --memory 3g -v C:/path/to/tlc-data:/data food-delivery-spark tlc_demand.py --trips /data/yellow_tripdata_2026-10.parquet --zones /data/taxi_zone_lookup.csv --month 2026-10 --out /data/demand
    docker run --rm --memory 3g -v C:/path/to/tlc-data:/data food-delivery-spark compare_pandas.py --trips /data/yellow_tripdata_2026-10.parquet --zones /data/taxi_zone_lookup.csv --month 2026-10 --out /data/compare

Use PowerShell or Command Prompt on Windows; Git Bash changes the `/data` paths.
