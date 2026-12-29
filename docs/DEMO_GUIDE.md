# Demo guide

A plan for a live demonstration of about 10 minutes, **run by one person**, a backup plan, and practice questions.
It follows the live demo checklist in the course guide.

**Never show a password, an email inbox, the `.env` file or the AWS account number.** Sign in before the
demo starts, and hide the browser's bookmarks bar.

## 1. Prepare beforehand

### One day before

- [ ] Sunil has run the whole demo twice, once with the backup plan. One other member can take over.
- [ ] Every member can say one sentence about their own part and answer the questions in section 5.
- [ ] Five accounts work: customer, restaurant (La Trattoria), **two drivers**, admin. Share passwords privately,
      not in the repository.
- [ ] The Spark image is built and the taxi files are downloaded
      ([instructions](../data-engineering/docs/PUBLIC_DATASET.md)).
- [ ] Sample ETL works on the demo laptop: first `python sample/make_sample_data.py` (once), then
      `python -m pipeline.run --source sample`.
- [ ] The whole project runs on one laptop as a backup (see [README](../README.md#quick-start)).
- [ ] Screenshots and one PDF report are saved on that laptop.

### 30 minutes before

- [ ] Open the live site and the dashboard. Both load with a padlock.
- [ ] Refresh the generated data, so "today" has orders. In Session Manager on the server:

  ```bash
  cd /opt/foodgy
  sudo docker compose run --rm seed python -m app.scripts.seed_restaurants --locations-only
  sudo docker compose run --rm seed python -m app.scripts.seed_demo
  sudo docker compose run --rm etl
  ```

  The first command is needed only once. It adds locations to the restaurants. **Never run the plain
  `docker compose run --rm seed` on the live server:** it resets the menus.

- [ ] Ask the assistant one question, to check that Gemini answers.
- [ ] Place and deliver one test order, so every screen is known to work. A rehearsal order is delivered in
      seconds, but the model predicts a real delivery. Under **Orders placed in the app** the error therefore
      looks huge. In the demo, show the figures for **Generated demo orders** and say why.
- [ ] In AWS, open three tabs: EC2 instance, S3 bucket (`processed/`), CloudWatch dashboard `foodgy`.
      The bucket's name and the menu at the top right contain the account number, so zoom in below them.
- [ ] Laptops on power, notifications off, browser zoom around 110%.

### Windows to keep open

| Window | Signed in as | Page |
|---|---|---|
| A | Customer | Home page, delivery address already saved, area **Indiranagar** |
| B | Restaurant | Dashboard, Orders |
| C | Driver, on a phone or in a narrow window | `/driver/login` of the **customer** site, choose **Indiranagar** under **Where you are** first, **then** go online. Keep this page open. |
| G | Second driver, in a narrow window | The same, but choose **Whitefield**, then go online. This driver is too far away and will *not* get the order. |
| D | Admin | Dashboard, Overview |
| E | Terminal | `data-engineering`, with the ETL and the Spark job already finished |
| F | AWS console | The three tabs above |

Use separate browser profiles or private windows. Two accounts in one profile sign each other out.
Drivers must use the customer site; the dashboard sends them there.

**Driver first, then online.** The driver chooses an area *before* going online, because waiting orders are
given out at that moment. A location expires after 5 minutes. The driver page renews it every 2 minutes, so
leave it open and keep the phone awake. Without a recent location the system takes the first available
driver, and the audit log says so.

### Starting without generated orders

The live site can also start empty, so that every order in the demo is a real one placed on stage. Then:

- **Skip** `seed_demo` in the list above. The Overview fills up from your first order.
- Place **two or three** orders, and leave one in progress, so the assistant has something to count.
- A demo order is delivered in seconds, so **Models** shows a huge error under **Orders placed in the app**.
  Say why, and point at the test results above it instead of **Generated demo orders**.
- **Hotspots**, **Late risk**, **Experiments** and **Ask Foodgy** work without any orders.

## 2. The demo

### What makes Foodgy different

> "Most delivery apps tell a driver what to do. Foodgy has to explain itself, and the driver can object."

| Claim | Show it |
|---|---|
| **It answers to the driver.** Each driver sees why they did or didn't get an order, in English or Kannada, what would have changed it, and can question it. | Driver page, **How orders are shared**; admin, **Driver questions** |
| **It checks itself.** The prediction is saved when the order is placed and compared with the real time after delivery. | **Models**, "How accurate are the models?" |
| **It tests its own idea.** Four ways of choosing a driver get exactly the same orders, traffic and weather. | **Experiments**, **Compare strategies** |
| **The AI does not make up numbers.** Figures come from the database; the AI only writes the sentences. | **Ask Foodgy**, **Reports** |

Do not claim that the machine learning beats every rule. It clearly beats first come, first served, and is
about equal to choosing the nearest driver. Saying so is a strength: we measured it.


One person clicks and speaks from start to end, so nothing has to be handed over. The others join for one
sentence each at the end, and for the questions.

| Time | Do this | Say this |
|---|---|---|
| 0:00 | **A:** the home page. Let the hero change once. | The opening words. |
| 0:30 | **A:** press **Veg**, then **All**. Open **La Trattoria**, **Add** a dish, **Checkout**. Point at the arrival time, then **Place order**. | "The arrival range comes from our model. The server sets the price, so nobody can change it in the browser." |
| 1:15 | **B:** **Accept order**, **Start preparing**, **Mark ready**. Point at A. | "The customer's page changes by itself." |
| 1:45 | **C**, the near driver: point at **Why this order?** | "Two drivers were free. The app tells this one why they got it." |
| 2:15 | **G**, the far driver: open the order under **How orders are shared**. Press **ಕನ್ನಡ**, then **English**. | "Most apps never mention the order you didn't get. Ours says who was closer, without the name, and how much closer this driver had to be. That number is calculated from the real score, not written by AI." **Pause.** |
| 3:00 | **G:** **Question this decision**, **I was closer**, **Send to an admin**. | "And the driver can object." |
| 3:15 | **D:** **Driver questions**. Point at the two bars. Type a short reply, **Send reply**. Show the reply in G. | "The admin sees every score behind the decision. A person answers, not a program." **Pause.** |
| 4:00 | **C:** **Accept delivery**, **Start a practice ride**, **I've picked it up**. Show the map in A. Then **Mark as delivered**, **Yes, it's delivered**. | "On a phone the map follows the real GPS. At this desk we simulate the ride, and the page says so." |
| 4:50 | **B:** **Menu**. Name `Paneer Tikka`, price `249`, **Write description**, **Add item**. **Edit** the price, **Save changes**, **Delete**. Then type `/admin` after the address. | "Create, read, update, delete. The AI writes a draft, a person decides. And the kitchen can't open the admin pages." |
| 5:40 | **D:** **Data upload**, **Menu items**, file `docs/demo/menu-upload-demo.csv`, **Upload file**. Then **E:** the finished ETL report and Spark output. | "Two rows saved, one duplicate removed, two rejected with the reason. The same idea cleans all our orders. Spark read 4.4 million real taxi trips." |
| 6:30 | **D:** **Late risk**, **Predict**. Change **Distance (km)** to 12, **Predict**. Then **Models**. | "Longer distance, higher risk. The score ranks orders; it is not a percentage. The average error is 5.2 minutes on simulated test data." |
| 7:15 | **D:** **Experiments**, **Compare strategies**. | "Same orders, four rules. Ours is about equal to the nearest driver, and we did not hide that." **Pause.** |
| 7:50 | **D:** **Ask Foodgy**: "How many orders were delivered?" Then **Reports**, **Write weekly report**. | "The numbers come from the database. The AI only writes the sentences." |
| 8:30 | **F:** EC2, S3, CloudWatch. GitHub, **Actions**, a green run. | "One small server, no open database port. Every change is tested before it is merged." |
| 9:00 | Back to the home page. | The closing words. Then each member says one sentence about their own part, from where they stand. |

**If time is short,** skip in this order: Spark, the report, editing the dish, the data upload. Never skip the
two drivers or the experiment.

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
| Upload | "2 of 5 rows saved"; row 5: must be a number from 0.01 to 10,000; row 6: no active restaurant has this name |
| Predict, starting values | 55.32 min, risk score 56 / 100, High |
| Predict, distance 12 | 77.32 min, risk score 77 / 100, High |
| Compare strategies | Average delivery: nearest 37.3, balanced 37.4, ML-assisted 37.9, first come first served 67.8. Late: ML-assisted 3.1%, nearest 4.3%. |

The experiment page uses three simulated shifts. The report uses ten, so the numbers differ a little.

### After the demo

Delete "Demo Garlic Bread" and "Demo Paneer Wrap", which the upload added to the menus of La Trattoria and
Spice Route.

## 3. The checklist, and where it is shown

| Course guide asks for | Time |
|---|---|
| Login; role-based access | Accounts signed in; 4:50 |
| CRUD | 4:50 |
| React dashboard | 3:15 |
| CSV upload, ETL, pandas, PySpark | 5:40 |
| Trained model, live prediction, metrics | 6:30 |
| AI chat, AI report | 7:50 |
| AI content | 4:50 |
| AWS, S3, CloudWatch | 8:30 |
| Architecture | Slide before the demo, [ARCHITECTURE.md](ARCHITECTURE.md) |
| Each member's contribution | 9:00 |

If the evaluators want to see a login, sign out of window D and in again.

## 4. Backup plan

| Problem | Do this |
|---|---|
| Internet is slow or gone | First try a phone hotspot. Otherwise use the local copy at `http://localhost:8080` and `http://localhost:8081`. Photos will be missing, and AI uses built-in answers. For AWS, show screenshots. |
| The live site is down | Use the local copy. Sunil looks at CloudWatch while the others continue. |
| Gemini fails | Nothing to do. The built-in text appears after at most 10 seconds. Say: "This is the fallback we designed." |
| A live update does not appear | Wait 15 seconds, or reload the page. |
| "Too many attempts" at login | Wait one minute. Everybody on the same Wi-Fi shares one address, so sign in well before the demo. |
| No driver gets the order | Check that the driver is **online** and has no unfinished delivery. Switch offline and online: waiting orders are offered again. |
| The driver has an old delivery | Finish it, then continue. |
| The second driver sees no decision | They were offline, or their location was older than 5 minutes. Choose the area again and place another order. |
| No estimated arrival is shown | Choose one of the eight areas for the address. Continue: ordering works without it. |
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
| What is unique here? | The dispatch has to answer to the driver: why, what would have changed it, and a way to object. |
| How do you know "9.4 km closer" is right? | We solve it from the saved score. An automatic test moves the driver by that distance, runs the real scoring again and checks that they now win. |
| Can a driver see who got the order? | No. They see only their own distance, place and what counted against them. |
| Does this fulfil the Karnataka gig worker law? | We don't claim that. Section 13 of Act 72 of 2025 is about informing workers on automated decisions, and it gave us the idea. |

### Arpitha S Patil – customer app

| Question | Short answer |
|---|---|
| How does the tracking page update? | It opens a WebSocket. When an event arrives, it loads the order again through the API. It also checks every 15 seconds in case the connection drops. |
| Can a customer change the price in the browser? | No. We send dish IDs and quantities. The server reads prices from the database. |
| Where are the cart and addresses kept? | Saved addresses are in the browser's local storage. The address of an order is stored with the order. |
| Which React ideas did you use? | Components, props, `useState`, `useEffect`, context for login and cart, and React Router. |
| Do you use Axios? | In the dashboard, yes. The customer app uses the browser's `fetch`. |
| Is there a live map? | Yes, with OpenStreetMap. It shows the driver's last shared position, only during the delivery and only to that customer. The house is the middle of the chosen area, because we do not look up exact addresses. |
| How do you know which dishes are vegetarian? | From the recipe's ingredients. Dishes with egg have their own mark. |
| Where does the arrival time come from? | From the server, when the customer has chosen an area. It is a likely range, not a promise. |
| Can customers pay online? | No. Payment is cash on delivery. |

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
| How do real orders get a prediction? | The server collects distance, weather, estimated traffic, kitchen load and nearby drivers, runs the models and saves the answer on the order. At delivery it saves the real time too. |
| How does ML-assisted dispatch choose? | Each driver with a recent location gets a cost: travel time to the restaurant, late risk, workload, vehicle and rating. The lowest cost wins, and the scores are saved. |
| Which models are used? | Histogram Gradient Boosting for time, Logistic Regression for late risk at ordering, K-Means for hotspots, Isolation Forest for unusual deliveries. |
| How good is the time prediction? | Average error 5.2 minutes on simulated test data. A simple formula has 5.6, and is slightly better at being within five minutes. |
| Why is the late-risk model weak? | When the order is placed we do not know the cooking time or the driver. ROC-AUC is 0.64. Only 29% of its warnings are right. |
| Does a risk score of 40 mean 40% are late? | No. The score only ranks orders. The model was trained to treat late and on-time orders as equally important, so its scores are higher than real chances. |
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
| How do you stop someone guessing passwords? | After a first burst, Nginx allows 10 login attempts a minute from one address. Passwords are stored as bcrypt hashes. |
| Where are the secrets? | In Parameter Store, encrypted. The server may read only our own path. |
| How do you reach the server without SSH? | With Session Manager. Access is controlled by IAM, and no port is open. |
| How does HTTPS work? | Caddy gets a free certificate and renews it. `sslip.io` turns the server's address into a host name. |
| What happens when code is merged? | GitHub tests it, builds the containers and publishes images. We update the live site ourselves with one command. |
| When do you get an alarm? | More than 5 server errors in 5 minutes, or the server failing its status check. |
| What if the server dies? | The site is down until we recreate it. The S3 snapshot has no personal data, so it is not a full backup. This is a known limit. |
| Why Docker? | The same containers run on a laptop, in the tests and on the server. |
