# Review Desk · Growathon 2026 submission

**Problem 4 — AI Customer Feedback Analyzer**

Customer Service and Sales · Individual entry · Growiota LLP

[Judge-facing PDF](https://github.com/Immortal-CyberGuy/growathon-2026-review-desk/blob/main/docs/Review-Desk-Submission.pdf) · [Live app](https://growathon-2026-review-desk.vercel.app) · [Public repository](https://github.com/Immortal-CyberGuy/growathon-2026-review-desk) · [Second-run CSV](https://raw.githubusercontent.com/Immortal-CyberGuy/growathon-2026-review-desk/main/data/homeware-with-refund.csv)

## Before recording

Aim for **3 minutes 45 seconds** at a conversational pace of about 125 words per minute. Read only the blockquotes aloud. Use the bold cues to time your clicks. The existing short recording has its own [91-second transcript](https://github.com/Immortal-CyberGuy/growathon-2026-review-desk/blob/main/demo/DEMO_SCRIPT.md).

1. Download **homeware-with-refund.csv** using the second-run CSV link above. If the browser displays text, save it with the `.csv` extension. It contains the original eight rows and one new refund review. Use this file only for the second run.
2. Open the live app in a clean browser window at 100% zoom. A 1440 × 900 viewport or a 1080p recording works well. Capture the browser and the text editor you will use for the downloaded report. Hide notifications and personal tabs.
3. Before starting the camera, click **Explore sample report**. Wait for **Improvement report → Overview**. Position the blue **First investigation** panel so the large **50%** is visible. Keep the cursor beside it.
4. Leave a beat after each question. When the app is waiting for a response, hold the shot until the named screen appears. The times below are editing targets. Read “R01” as “review one” and “three of six” for “3/6”.

## Recording script

### 0:00–0:13 · Open with the result

**On “Half”** point at **50%** on the right of the blue panel. Trace across to “3 of 6 analyzed reviews.” Pause after the question. Keep this result on screen.

> Half these reviews mention late delivery. In a moment, that figure will fall to forty-three percent. Does that mean the shop got faster? Watch what happens.

### 0:13–0:30 · Introduce the problem

**On “Review Desk”** click **New analysis** at the top right. Rest the cursor over **Review source**. On “Which complaint” move to **Try sample**. Wait there for the next line.

> I built Review Desk, an AI customer feedback analyzer, for Growathon’s fourth challenge. Imagine you run this shop. You have ten minutes before a meeting and hundreds of comments to read. Which complaint do you investigate first?

### 0:30–0:50 · Establish what gets counted

**On “small example”** click **Try sample → Inspect redacted preview**. Point across the four totals. On “One review appears twice” expand **Intake diagnostics (2)** beneath the table. Show source rows 7 and 8. On “six reviews” scroll back to **Analysis settings**.

> I’ll start with a small example we can check by hand. This fictional homeware shop has eight rows. One review appears twice under the same ID, and one row is empty. Review Desk shows both exclusions. That leaves six reviews to analyze.

### 0:50–1:10 · Explain the agent while it runs

**On “The agent”** click **Analyze reviews** on the right. Let **Reading your reviews** pass naturally. When **Improvement report** opens, point to **Analyzed / eligible**. On “inspection” scroll until **Sentiment** is visible.

> The agent breaks a review into individual opinions. It uses language rules and a model trained on English and Spanish examples to identify each topic and its sentiment. Python checks every quoted phrase against the review. Unclear cases can be set aside for inspection.

### 1:10–1:26 · Explain the apparent mismatch

**On “One review”** trace the four **Sentiment** rows on the right. On “why” point at **Reviews with complaints** above them. On “Let’s open it” move to the **Delivery** card in **Ranked improvements**.

> One review is positive, three are negative, one is mixed and one is neutral. So why are there four reviews with complaints? Because the mixed review contains a complaint too. Let’s open it.

### 1:26–1:47 · Show both sides of one review

**On “Listen”** click **View 3 supporting reviews** under Delivery. Read the customer’s sentence while the delivery phrase is highlighted. As you finish “too slow,” click **Clear filters** at the right and choose **R01** in the **Review** dropdown. Point first at **Product · Positive**, then **Delivery · Negative**.

> Listen to this customer. “The mug feels sturdy, but delivery took nine days and was too slow.” The product team gets the praise. The delivery team gets the complaint. Both teams can see the words behind that decision, in the very same sentence.

### 1:47–2:04 · Prove the categories overlap

**On “This customer”** change the **Review** dropdown from **R01** to **R06**. On “two problems” show **Packaging · Negative** and **Delivery · Negative**. Scroll slightly up to reveal **Back to Delivery priority**.

> This customer says, “The box was crushed and delivery was two days late.” That’s one review with two problems. It counts once under packaging, once under delivery and once in the overall count of reviews with complaints.

### 2:04–2:22 · Challenge the recommendation

**On “Three reviews”** click **Back to Delivery priority**. Point to the contributing IDs **R01**, **R02** and **R06**. On “review four” click **R04** under **Contrasting positive review**. Pause on “my mug arrived on time.”

> Three reviews put delivery first. Now look at review four. This customer’s mug arrived on time. I’d pull up all four order histories and ask where the three delayed orders started to fall behind.

### 2:22–2:45 · Deliver the improvement report

**On “meeting”** click **Back to Delivery priority**. Point to **Suggested owner** on “fulfillment lead” and **Investigation** on “Compare.” Press **Home** and click **Download report**. Cut the file-opening delay. Open the newest `review-desk-…-r2.md` in a text editor, press **Ctrl+F**, search for `## 1. Delivery` and close Find. On “baseline” hold the exported section with **3/6 (50.0%)** visible.

> Here’s what I’d take into the meeting. The report gives the fulfillment lead the review IDs and a first step. Compare the promised and actual arrival dates. It also gives us a baseline. Next time we meet, we can check the same measure on a comparable batch.

### 2:45–3:05 · Change one thing

**On “experiment”** return to the app. Click **New analysis → Choose CSV** and open **homeware-with-refund.csv**. Click **Inspect redacted preview**. Show **9 rows received** and **7 eligible reviews**. Read the added review with **R07** on source row 9 in view. On “Seven reviews” scroll back to **Analyze reviews** and click it.

> Now for the experiment. I’ve kept every original row and added one review. “The packing was excellent, but my promised refund is a week late.” Seven reviews now qualify. While the agent runs, remember the original number. Three reviews complained about delivery.

### 3:05–3:24 · Verify the new finding

**On “new finding”** scroll to **#4 Returns and refunds**. Point to **Returns lead** and click the **R07** citation. On “the date the shop promised” click **Clear filters → Review → R07**. Hold on both **Packaging · Positive** and **Returns and refunds · Negative**.

> Here’s the new finding. The overdue refund goes to the returns lead, who can check the date the shop promised. The same customer praised the packing. We’ve gained a new complaint, but this customer said nothing about delivery.

### 3:24–3:45 · Answer the opening question

**Before “There’s our forty-three percent”** click an empty margin, press **Home** and click **Overview**. Hold on the rounded **43%** in the blue panel. On “same three complaints” scroll to the first **Delivery** card and point to **3/7 · 42.9%**. Leave the final frame still for two seconds.

> There’s our forty-three percent. Did delivery improve? We still have the same three complaints. What changed was the number of reviews, from six to seven. I’d take those three orders to fulfillment and the refund to returns. That’s the decision Review Desk helped me make.

## Check the recording before upload

| What to verify | What the recording should show |
|---|---|
| Intake | Eight rows, six eligible reviews, one duplicate and one blank. |
| Sentiment | R01 has two visible observations, with positive product and negative delivery labels. |
| Categorization | R06 has packaging and delivery complaints. R04 provides contrasting delivery praise. |
| Improvement report | The downloaded Markdown shows Delivery, R01/R02/R06, a fulfillment lead, proposed investigation and follow-up measure. |
| Fresh analysis | R07 is the ninth CSV data row and the seventh accepted review. The new refund issue appears alongside the same three delivery complaints. |
| Final comparison | The first batch shows 3/6 (50%). The second shows 3/7 (42.9%). The blue panel rounds this to 43%. |

If the sample opens directly in the report, click **New analysis → Try sample** to show the preview. If only one opinion appears for R01 or R07, select **Clear filters** before choosing the review again. If the export opens as rendered Markdown, search for **1. Delivery**.

## Text for the submission form

**Project title**

Review Desk — AI Customer Feedback Analyzer

**Assigned use case**

4 · Customer Service and Sales · AI Customer Feedback Analyzer

**Business problem**

A retailer can receive praise and a complaint in the same review. Reading and tallying each comment takes time, and assigning one sentiment to the entire review can hide which team needs to act.

**Project description**

Review Desk analyzes English and Spanish customer feedback from CSV files. It identifies positive and negative opinions by topic, checks quotations against the source and ranks complaints by distinct affected reviews. The downloadable improvement report includes evidence, a suggested owner, an investigation and a follow-up measure. In the homeware example, three of six reviews flag delivery. Adding one refund review changes the percentage while the three delivery complaints stay visible. A manager can inspect the original wording, correct a label and compare report revisions.

**Tools and approach**

The public version uses HTML, CSS, JavaScript, IndexedDB and a Python function on Vercel. A supervised nearest-neighbor classifier and language rules identify opinions. Python validates evidence and calculates rankings. The desktop edition uses FastAPI and SQLite with optional Gemini or OpenAI inference. The project includes original examples and training data developed with AI coding assistance. [Technology and dependency credits](https://github.com/Immortal-CyberGuy/growathon-2026-review-desk#project-materials)

**Code and application**

- [GitHub repository](https://github.com/Immortal-CyberGuy/growathon-2026-review-desk)
- [Live application](https://growathon-2026-review-desk.vercel.app)
- [Submission PDF for the evaluation team](https://github.com/Immortal-CyberGuy/growathon-2026-review-desk/blob/main/docs/Review-Desk-Submission.pdf)

## Submission checklist

**Deadline — before 6:00 PM IST on 24 December 2026.** The event materials say the organizers will share the submission form during the hackathon.

- [x] Working problem 4 prototype and accessible source.
- [x] Project PDF, form description, attribution and [test results](https://github.com/Immortal-CyberGuy/growathon-2026-review-desk/blob/main/TESTING.md).
- [x] Rehearsed sample and second-run CSV with verified outputs.
- [ ] Record the narrated walkthrough above. Play the finished file once and check that the exported report and highlighted quotes are readable.
- [ ] Upload the selected recording to Google Drive. Under **Share → General access**, choose **Anyone with the link → Viewer**. Play it from a signed-out window. The participant instructions also allow YouTube.
- [ ] Open the organizers’ submission Google Form. Enter your participant details, select use case 4, and paste your repository and video URLs. Include the app and PDF wherever the form allows.
- [ ] Confirm the details, submit before the deadline and save the confirmation or receipt.
