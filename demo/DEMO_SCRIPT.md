# Review Desk · Demo script

**Growathon 2026, problem 4 — AI Customer Feedback Analyzer.** Read the right-hand column aloud while playing the captioned recording. The times mark the beginning of each shot. Take a breath when the highlighted customer quote appears.

[Play the recording](https://growathon-2026-review-desk.vercel.app/demo/review-desk-demo.mp4) · [Open the app](https://growathon-2026-review-desk.vercel.app)

<!-- recorded scenes -->
| Start | On screen | What to say |
|---|---|---|
| 0:00 | The shop owner's question | A customer likes their new mug. It took nine days to arrive. What should the shop fix first? |
| 0:07 | From eight rows to six reviews | I’ll give Review Desk eight rows from a homeware shop. One review appears twice and one is blank, leaving six to analyze. |
| 0:17 | The agent reads the batch | The model looks for praise and complaints in each review. To include an observation, it has to quote words the customer actually wrote. |
| 0:27 | The first investigation | Four reviews raise complaints. Three flag delivery, one flags checkout, and one flags packaging. A crushed box arrived late, so that review counts in two places. |
| 0:38 | Open the three sources | Open the three delivery complaints. In review one, the customer calls the mug sturdy, then says delivery took nine days. The report keeps both opinions. |
| 0:49 | Check the other experience | Another customer says their mug arrived on time. The fulfillment lead can start by comparing promised and actual arrival dates for the three reported delays. |
| 1:00 | Take the report to the meeting | I can download the evidence, the proposed action and a measure for next time — the share of reviews that report a delivery problem. |
| 1:10 | Try a new review | Now I’ll add a review the sample didn’t have. The packing was excellent, but the promised refund is a week late. |
| 1:20 | Give the new complaint an owner | The new report gives the returns lead a refund to investigate. Follow review seven and you can see exactly what the shop got right, too. |
<!-- end recorded scenes -->

## Present it live

1. Choose **Try sample**. Expand the row diagnostics, then select **Analyze reviews**. Pause at the first investigation so the audience can read the three-of-six result.
2. Open **View 3 supporting reviews** on Delivery. Read R01’s full sentence, return to Delivery, then open its positive citation **R04**. Give the audience a moment to spot “on time.”
3. Return to the priority and download the Markdown improvement report. Show the owner, action, follow-up measure and evidence IDs.
4. Upload a copy of the sample CSV with the following line appended. Run analysis, open **Returns and refunds**, then open **R07**. The customer praises the packaging and criticizes the refund delay.

```csv
shop-108,"The packing was excellent, but my promised refund is a week late.",2026-12-22
```

## If a judge asks

**What does the AI decide?** The public model breaks reviews into observations, assigns topic and polarity, and proposes an excerpt for each one. Python checks that the excerpt occurs in the source, counts distinct reviews and applies the ranking rules. A category with more affected reviews ranks first. An explicit blocker breaks a count tie.

**How reliable is the public model?** On the original 40 synthetic English reviews, it analyzed 36. Its sentiment macro-F1 was 0.814 and complaint micro-F1 was 0.781. On 40 independently written English reviews, those figures were 32 analyzed, 0.659 and 0.667. A shop owner can open the source, correct an interpretation and compare report revisions. [Evaluation and limitations](https://github.com/Immortal-CyberGuy/growathon-2026-review-desk/blob/main/TESTING.md)

**What can the owner conclude?** Three of the six analyzed sample reviews describe delivery problems. Their words identify orders worth investigating. The fulfillment lead still needs the order records to establish where a delay occurred.
