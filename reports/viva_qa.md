# Airlinify viva Q&A

### Who uses Airlinify and what does it predict?

A PIA revenue analyst uses it to compare public listings and review advisory prices. The fare model estimates the listed price in PKR. The pricing rule uses that estimate alongside market context and booking pace.

### Why LightGBM?

It can learn interactions among airline, baggage allowance, departure timing and lead time. On 340 later listed fares, its mean absolute error was PKR 2,150.38 versus PKR 2,543.23 for the stronger median baseline. The report also shows per-airline results because performance varies by carrier. [Fare-model report](fare_model.md)

### How did you prevent data leakage?

Repeated scrapes and baggage options from one flight stay together. Training uses earlier departures and scrape dates, and evaluation uses later ones. Flight code identifies records for joins and stays out of the model inputs.

### What do the price index and booking pace mean?

The price index compares a client quote with the median public rival fare for the matching baggage class. Booking pace compares seats sold divided by capacity with the expected share at that lead time. A gap exceeding eight percentage points gets an Ahead or Behind label.

### Why serve a rule first?

An analyst can see the rule’s logic, market position and guardrails before deciding. The seat-factor rule led all nine scenario and sensitivity comparisons on 25 held-out PIA flights. [Scenario results](seat_factor_variation.md)

### Why tabular Q-learning, and what happened?

A table makes it easy to inspect the value learned for each price move under a combination of lead time, occupancy, pace, price position and weekday. It learned from Simulated daily ticket revenue. It trailed the seat-factor rule in all nine comparisons, so the API serves the rule.

### Why is demand Simulated?

The source workbooks contain public listings and placeholder DCS fields. The simulator supplies hypothetical shoppers, price-sensitive purchase probabilities and noisy rival prices. The scenario settings explore how that assumed market affects advice.

### Why does a human approve the recommendation?

The analyst has operational context such as inventory and promotions. They can apply, override within guardrails, or decline a quote. The decision and any later Undo are stored locally in the audit log.

### What would you do with real DCS data?

Use time-stamped booked seats and known capacity to calibrate booking curves, then validate them on later flights. Pair bookings with price history and shopper exposure where available before estimating price sensitivity. The API already gives usable actual readings priority, and the optional fare-model load feature has its own minimum-data check.

### What limits the conclusions?

Seven uneven scrape dates make it difficult to isolate lead time from the calendar, and baggage products differ by airline. The fare model uses domestic carriers as the proxy for direct service because the workbooks lack stop counts. The policy results depend on the Simulated booking assumptions and require real-flight validation.
