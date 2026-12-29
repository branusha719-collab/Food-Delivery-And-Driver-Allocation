# Demo guide

A plan for a live demonstration of 10 to 12 minutes, a backup plan, and practice questions.
It follows the live demo checklist in the course guide.

**Never show a password, an email inbox, the `.env` file or the AWS account number.** Sign in before the
demo starts, and hide the browser's bookmarks bar.

## 1. Prepare beforehand

### One day before

- [ ] Every member has run through their part twice, once with the backup plan.
- [ ] Four accounts work: customer, restaurant (La Trattoria), driver, admin. Share passwords privately,
      not in the repository.
- [ ] The Spark image is built and the taxi files are downloaded
      ([instructions](../data-engineering/docs/PUBLIC_DATASET.md)).
- [ ] Sample ETL works on the data engineer's laptop: first `python sample/make_sample_data.py` (once), then
      `python -m pipeline.run --source sample`.
- [ ] The whole project runs on one laptop as a backup (see [README](../README.md#quick-start)).
- [ ] Screenshots and one PDF report are saved on that laptop.

### 30 minutes before

- [ ] Open the live site and the dashboard. Both load with a padlock.
- [ ] Refresh the generated data, so "today" has orders. In Session Manager on the server:

  ```bash
  cd /opt/foodgy
  sudo docker compose run --rm seed python -m app.scripts.seed_demo
  sudo docker compose run --rm etl
  ```

- [ ] Ask the assistant one question, to check that Gemini answers.
- [ ] Place and deliver one test order, so every screen is known to work.
- [ ] In AWS, open three tabs: EC2 instance, S3 bucket (`processed/`), CloudWatch dashboard `foodgy`.
- [ ] Laptops on power, notifications off, browser zoom around 110%.

### Windows to keep open

| Window | Signed in as | Page |
|---|---|---|
| A | Customer | Home page, delivery address already saved |
| B | Restaurant | Dashboard, Orders |
| C | Driver, on a phone or in a narrow window | `/driver/login` of the **customer** site, then **online** |
| D | Admin | Dashboard, Overview |
| E | Data engineer's laptop | Terminal in `data-engineering` |
| F | AWS console | The three tabs above |

Use separate browser profiles or private windows. Two accounts in one profile sign each other out.
Drivers must use the customer site: the driver page inside the dashboard belongs to the old backend.

## 2. The demo

| Time | Who | Do this | Say this |
|---|---|---|---|
| 0:00 | Sunil | Show the architecture diagram in [ARCHITECTURE.md](ARCHITECTURE.md). | "Foodgy takes food orders and chooses drivers. React in front, FastAPI behind, MongoDB for live data. All people and past orders you see are generated." |
| 0:45 | Arpitha | **A:** open **La Trattoria**, press **Add** on a dish, **Checkout**, **Place order**. | "The browser sends only the dish and the quantity. The server decides the price." |
| 1:30 | Abhishek | **B:** the order appears under **New**. Press **Accept order**, **Start preparing**, **Mark ready**. Point at window A. | "The customer's page changes by itself, through a WebSocket." |
| 2:15 | Arpitha | **C:** **Accept delivery**, **I've picked it up**, **Mark as delivered**, **Yes, it's delivered**. In A, give a star rating. | "The system chose this driver as soon as the food was ready. If the driver declines, it asks another one." |
| 3:00 | Nandana | **B:** **Menu**. Type the name `Paneer Tikka`, price `12.99`, press **Write description**. Read it, press **Add item**. Then **Edit** the price, **Save changes**, and **Delete** the dish. | "This is create, read, update and delete. The AI writes a draft; a person decides to save it." |
| 3:45 | Nandana | **B:** put `/admin` at the end of the address and press Enter. The page says "You don't have access to this area". | "The page is blocked here, and the server also checks the role on every request." |
| 4:15 | Abhishek | **D:** **Overview**. Point at sales, busy hours and stages. Then **Audit log**: the order from a minute ago is there. | "Late means over 45 minutes: 40 promised plus 5 extra." |
| 5:00 | Srivallaba | **D:** **Data upload**, **Menu items**, choose [`menu-upload-demo.csv`](demo/menu-upload-demo.csv), **Upload file**. | "Five rows: two saved, two rejected with a reason, one duplicate removed. pandas does the checking." |
| 5:30 | Srivallaba | **E:** `python -m pipeline.run --source sample`, then open `output/quality/report.md`. | "We planted 6 mistakes in this sample. The 6 bad orders go to quarantine with a rule number. The same code fills PostgreSQL." |
| 6:15 | Srivallaba | **E:** show the result of the Spark job, started before the demo (command below). | "4.4 million real taxi trips. pandas was faster, because one month fits in memory. Spark is for data that does not." |
| 6:45 | Anusha | **D:** **Late risk**, press **Predict**. Change **Distance km** to `12`, press **Predict** again. | "A longer distance gives a longer time and a higher risk. The models learned from simulated data, and the page says so." |
| 7:30 | Anusha | **D:** **Models**, then the tables in [FINAL_REPORT.md, section 7](FINAL_REPORT.md#7-machine-learning-results). | "Average error 5.2 minutes, against 5.6 for a simple formula. That is better, but not by much." |
| 8:15 | Anusha | **D:** **Experiments**, **Compare strategies**. | "Same orders, four rules. ML-assisted and nearest driver are about equal. We did not hide that." |
| 8:45 | Abhishek | **D:** **Ask Foodgy**: `How many orders are in progress?` Then **Reports**, **Write weekly report**, **Download PDF**. | "The numbers come from the database. The AI only writes the sentences, and we check its numbers." |
| 9:45 | Sunil | **F:** EC2 instance, S3 `raw/` and `processed/`, CloudWatch dashboard and alarms. | "One small server. No open database port and no SSH. Every night a snapshot goes to S3 and starts a Lambda function." |
| 10:45 | Sunil | GitHub: the Actions tab with a green run. Each member says one sentence about their part. | "Every pull request is tested before it is merged." |
| 11:30 | All | Questions. | |

<!-- LIVE-ML:DEMO -->

**If time is short,** skip in this order: Spark, the PDF download, the audit log, editing the dish.

### Commands for window E

```bash
# ETL on sample data (a few seconds)
python -m pipeline.run --source sample
```

```powershell
# Spark on the taxi data. Start it before the demo and leave the output on screen.
docker run --rm --memory 3g -v C:/path/to/tlc-data:/data food-delivery-spark tlc_demand.py --trips /data/yellow_tripdata_2026-10.parquet --zones /data/taxi_zone_lookup.csv --month 2026-10 --out /data/demand
```

### Expected results

| Step | You should see |
|---|---|
| Upload | "2 of 5 rows saved"; row 5: price must be from 0.01 to 10000; row 6: no active restaurant has this name |
| Predict, starting values | 55.8 min, risk 38%, MEDIUM <!-- LIVE-ML:CHECK --> |
| Predict, distance 12 | 78.35 min, risk 61%, HIGH |
| Compare strategies | Average delivery: nearest 37.3, balanced 37.4, ML-assisted 37.9, first come first served 67.8. Late: ML-assisted 3.1%, nearest 4.3%. |

The experiment page uses three simulated shifts. The report uses ten, so the numbers differ a little.

### After the demo

Delete "Demo Garlic Bread" and "Demo Paneer Wrap", which the upload added to the menus of La Trattoria and
Spice Route.

## 3. The checklist, and where it is shown

| Course guide asks for | Time |
|---|---|
| Login; role-based access | Accounts signed in; 3:45 |
| CRUD | 3:00 |
| React dashboard | 4:15 |
| CSV upload | 5:00 |
| ETL and pandas cleaning | 5:00 and 5:30 |
| PySpark | 6:15 |
| Trained model, live prediction | 6:45 |
| Evaluation metrics | 7:30 |
| AI chat, AI report | 8:45 |
| AI content | 3:00 |
| AWS, S3, CloudWatch | 9:45 |
| Architecture | 0:00 |
| Each member's contribution | 10:45 |

If the evaluators want to see a login, sign out of window D and in again.

## 4. Backup plan

| Problem | Do this |
|---|---|
| Internet is slow or gone | First try a phone hotspot. Otherwise use the local copy at `http://localhost:8080` and `http://localhost:8081`. Photos will be missing, and AI uses built-in answers. For AWS, show screenshots. |
| The live site is down | Use the local copy. Sunil looks at CloudWatch while the others continue. |
| Gemini fails | Nothing to do. The built-in text appears after at most 10 seconds. Say: "This is the fallback we designed." |
| A live update does not appear | Wait 15 seconds, or reload the page. |
| No driver gets the order | Check that the driver is **online** and has no unfinished delivery. Switch offline and online: waiting orders are offered again. |
| The driver has an old delivery | Finish it, then continue. |
| Signed out in the middle | A login lasts 60 minutes. Sign in again. |
| The ETL fails | Open the report saved the day before. |
| A laptop breaks | Every member can sign in to the live site from another one. |

**Local copy:** start it an hour before, with the commands in the
[README](../README.md#quick-start), and create the accounts there too. The images must already be built,
because building needs internet.

## 5. Practice questions

Answer in your own words. "We did not do that" is a good answer when it is true.

### Everyone

| Question | Short answer |
|---|---|
| Is the data real? | No. Customers, drivers and orders are generated, and so is the ML training data. The taxi data is real and public. |
| What was the hardest result to accept? | ML-assisted dispatch did not clearly beat the nearest-driver rule. |
| Why two backends in the repository? | `backend/` is our old mini project in Node.js. Only `fastapi-backend/` runs. |
| What would you do next? | Collect real delivery times and test the models on them. |

### Arpitha S Patil – customer app

| Question | Short answer |
|---|---|
| How does the tracking page update? | It opens a WebSocket. When an event arrives, it loads the order again through the API. It also checks every 15 seconds in case the connection drops. |
| Can a customer change the price in the browser? | No. We send dish IDs and quantities. The server reads prices from the database. |
| Where are the cart and addresses kept? | Saved addresses are in the browser's local storage. The address of an order is stored with the order. |
| Which React ideas did you use? | Components, props, `useState`, `useEffect`, context for login and cart, and React Router. |
| Do you use Axios? | In the dashboard, yes. The customer app uses the browser's `fetch`. |
| Is there a live map? | No. We show a progress line, and the driver has a Google Maps link. |
| Can customers pay online? | No. They pay the driver. The payment methods page is only a design sample. |

### Abhishek Kumar A – dashboards

| Question | Short answer |
|---|---|
| Which chart library? | Recharts. |
| Does the restaurant dashboard hide other restaurants' data? | The server does. It adds the restaurant's ID to every query, so the browser never receives other data. |
| Where do the overview numbers come from? | From orders in MongoDB, through `/api/analytics/overview`. Sales count delivered orders only. |
| How do large tables stay fast? | The server sends one page at a time and does the filtering and sorting. |
| What happens to a bad CSV row? | It is rejected with its row number, column and reason. Good rows are still saved. |
| Why does the CSV export put a quote before some text? | A cell that starts with `=` could run as a formula in a spreadsheet. The quote stops that. |
| Is the hotspot page a real map? | No. It is a chart of longitude and latitude. |

### Nandana Umesh – backend

| Question | Short answer |
|---|---|
| Why FastAPI? | It checks input with typed schemas, creates API documentation, supports WebSockets, and shares Python with our ML code. |
| How are passwords stored? | As bcrypt hashes. We can check a password but not read it back. |
| What is in the login token? | User ID, role, and start and end time. It is signed, not encrypted. It lasts 60 minutes. The role is read again from the database on every request. |
| What stops two orders from getting the same driver? | One atomic update reserves the driver only if they are still free. The second request finds nothing and tries another driver. |
| What is the difference between 401, 403 and 409? | 401: not signed in. 403: signed in but not allowed. 409: not possible in the current state, for example cancelling a delivered order. |
| Why does another customer's order give 404 and not 403? | So nobody can find out which order IDs exist. |
| Why only one server process? | WebSocket connections are kept in its memory. More processes would need something like Redis. |
| Why MongoDB for orders? | An order with its items and history is one document and is always read together. |

### Srivallaba Datta – data engineer

| Question | Short answer |
|---|---|
| What does ETL do here? | Extract from MongoDB, Excel or CSV; check and flatten with pandas; load into files and PostgreSQL. |
| What happens to bad records? | Orders with errors go to quarantine with the rule number. Warnings are loaded and counted. |
| What if you run it twice? | Nothing doubles. Each run replaces the tables in one transaction. |
| Why PostgreSQL as well as MongoDB? | SQL joins and totals are easier on flat tables. The app itself does not need PostgreSQL. |
| Why was Spark slower? | One month of data fits in memory. Spark spends time starting and coordinating. It helps when data does not fit on one machine. |
| How is personal data handled? | Names, emails, passwords, addresses and comment text are removed at the first step. |
| What starts the Lambda function? | A `.json` file arriving in the `raw/` folder of the S3 bucket. |
| Does the upload page start the Lambda? | No. The upload page saves checked rows in MongoDB directly. |
| Fact or dimension table? | A fact is an event, such as an order. A dimension describes something, such as a restaurant. |

### Anusha B R – AI and ML

| Question | Short answer |
|---|---|
| Which models are used? | Histogram Gradient Boosting for time, Logistic Regression for late risk at ordering, K-Means for hotspots, Isolation Forest for unusual deliveries. |
| How good is the time prediction? | Average error 5.2 minutes on simulated test data. A simple formula has 5.6, and is slightly better at being within five minutes. |
| Why is the late-risk model weak? | When the order is placed we do not know the cooking time or the driver. ROC-AUC is 0.64. Only 29% of its warnings are right. |
| Then why use it? | As a hint. It finds about two thirds of late orders. It never decides alone. |
| Why not show accuracy first? | Only 24% of orders are late. "Always on time" gives 76% accuracy and finds no late order. |
| Why split by time? | In real life we predict the future from the past. A random split would mix them. |
| What is data leakage, and how did you avoid it? | Using information you would not have yet. We leave out driver, cooking time and later times when predicting at ordering. |
| Did you use KNN or a decision tree? | Not as single models. We used Random Forest and boosting, which are built from many trees. |
| How do you stop the AI from inventing numbers? | It only gets facts from our database. In reports and drafts, an answer with a number that is not in the facts is thrown away. |
| Does the AI see personal data? | We remove names, emails, phones and addresses by field and by pattern. Unusual text could still slip through. |

### Sunil J – cloud and integration

| Question | Short answer |
|---|---|
| What runs on AWS? | One EC2 `t3.small` with Docker Compose, S3, Lambda, Parameter Store, CloudWatch, SNS and a budget alert. |
| Why no RDS? | Cost. PostgreSQL runs in a container. We lose managed backups. |
| Where are the secrets? | In Parameter Store, encrypted. The server may read only our own path. |
| How do you reach the server without SSH? | With Session Manager. Access is controlled by IAM, and no port is open. |
| How does HTTPS work? | Caddy gets a free certificate and renews it. `sslip.io` turns the server's address into a host name. |
| What happens when code is merged? | GitHub tests it, builds the containers and publishes images. We update the live site ourselves with one command. |
| When do you get an alarm? | More than 5 server errors in 5 minutes, or the server failing its status check. |
| What if the server dies? | The site is down until we recreate it. The S3 snapshot has no personal data, so it is not a full backup. This is a known limit. |
| Why Docker? | The same containers run on a laptop, in the tests and on the server. |
