# Data reconnaissance: FY25 Q2

Five transcripts, all from the NSE archive (`https://nsearchives.nseindia.com/corporate/<file>`).
All five are text PDFs; none needs OCR.

| Company | File | Pages | Turns | Layout | Q&A starts at |
| --- | --- | --- | --- | --- | --- |
| Infosys | `INFY_22102024201421_SEfiling_Earningscalltranscript.pdf` | 43 | 106 | name alone on a line; press conference first in the same PDF | moderator prompt |
| HDFC Bank | `HDFCBANK_25102024160334_SETranscriptofEarnings19102024.pdf` | 17 | 91 | `Name:` | moderator prompt |
| Hindustan Unilever | `HINDUNILVR_29102024192209_SEIntimationTranscript29102024Signed.pdf` | 43 | 84 | `Name:` | moderator prompt |
| Sun Pharma | `SUNPHARMA_04112024180318_IntimationSE20241104EarningsCallTranscriptQ2FY25.pdf` | 23 | 172 | `Name:` | moderator prompt |
| Mahindra & Mahindra | `M&M_11112024143833_SEIntimationregardingTranscriptofAnalystMeetNovember111124.pdf` | 20 | 46 | bulleted `Name – Title:`, sometimes wrapped; analysts often just "Participant" | printed heading |

The speaker lists, roles and Q&A start were read through for each. Turn-by-turn checking against
the PDFs is the Phase 1 quality check and has not been done.

## Findings

- **NSE announcements can be queried by script.** The API on `www.nseindia.in` (NSE now redirects
  there from `.com`) returned every announcement for a symbol over 17 months in one call. For the
  five first-choice companies it listed a transcript filing for all 30 company-quarters from FY24
  Q1 to FY25 Q2.
- **A filing is not always the transcript.** Maruti's six filings are one-page letters pointing to
  its website, so Mahindra & Mahindra stands in as the auto company. Maruti needs the
  company-site fallback in Phase 1. The transcript link that web search gives for Maruti, on
  `marutistoragenew.blob.core.windows.net`, now redirects to an unrelated site; do not use it.
- **Transcripts do not state the call time.** None of the five does. The notice filed before the
  call does (HDFC Bank: 18:00 IST on 19 October 2024), so day 0 needs those notices as well.
- **Yahoo has zero-volume stock rows on some holidays** (15 January 2026). Dates without an index
  close are dropped.
- **"Question" is on the Loughran-McDonald negative list.** It was by far the most frequent
  negative word in these five calls, and removing it cut Infosys's negative share in Q&A from 11.9%
  to 4.7% of sentences. The scorer ignores it, along with "good" in greetings.

## Nifty 100 history

`config/index_membership.csv` is rebuilt from NSE's constituent file of 22 December 2026 by undoing
the changes in 11 NSE Indices press releases (`config/nifty100_changes.csv`). Every change fits and
the count is exactly 100 on each quarter start from FY23 Q1 to FY26 Q4.

- Symbols that stayed in the index carry today's name (for example ETERNAL, once ZOMATO). NSE's
  announcement search also files a company's whole history under its latest symbol, so no table of
  old symbols is needed there.
- Two things are left out: the Tata Motors DVR line, a second share class of a company already in
  the index, and demerged companies that sat in the index for a few days.
- The September 2026 changes were read from a stored copy of the release, not the PDF itself.

## Phase 1 state, 23 December 2026

Of 1,600 company-quarters, 1,410 (88.1%) have a transcript filing on NSE.

| Status | Company-quarters |
| --- | --- |
| Usable: parsed and passes the automatic checks | 1,182 |
| Filing is only a letter pointing to the company's website | 153 |
| No Q&A found (Reliance and Jio Financial often publish the presentation only) | 22 |
| Speaker roles uncertain | 17 |
| Call is not about the quarter's results (a deal, or a yearly investor day) | 14 |
| Layout not recognised | 12 |
| Download failed | 4 |
| Opening could not be read | 4 |
| Repeats the company's earlier call (HDFC Life, FY25 Q3) | 1 |
| Call for journalists only (ICICI Lombard, FY24 Q4) | 1 |

That is 73.9% of all company-quarters and 83.8% of those with a filing. The target was 85% of all,
and going ahead with about 75% was agreed on 23 December. Most of the 190 quarters without a
filing belong to companies that publish no transcript on NSE, such as ITC and Bajaj Holdings.

About 200 of these transcripts came from company websites, through the link in the exchange letter
or the investor pages in `config/investor_pages.csv`. Each is accepted only if its date, title or
file name fits the quarter.

### Check against the PDFs

Two samples of 30 calls were compared with their PDFs: who speaks, in which role, where the Q&A
starts, and how many of the PDF's words are kept. The first sample exposed several faults, which
were fixed. In the second, fresh sample about 20 of 3,100 turns were wrong (99% right, against a
target of 95%), nearly all from press calls filed in the same PDF, which are now removed. The
checked roles of 58 calls are kept in `tests/fixtures/hand_checked_speakers.csv`.

### Call times

Transcripts rarely state the time, so it is read from the notice filed before the call: 843 of
1,182 calls (71%) have one. The rest use the next trading day. A time more than 90 minutes before
the results reached the exchange is taken for another event.

### Known limits

- **Demergers:** NSE lists nine in the price period. Yahoo's scaling is kept where it leaves a
  plausible move; Tata Motors, Vedanta and Motherson are rescaled to NSE's opening auction price
  instead. Trent's bonus was scaled back to January 2026 only, and is corrected in
  `config/price_corrections.csv`. Event windows leave out the ex-dates in
  `data/interim/demergers.csv`, because the return on those days isn't really known.
- **ICICI Prudential Life:** NSE lists no announcements under `ICICIPRULI` and Yahoo has prices only
  from July 2026.
- **No Yahoo prices** for HDFC Ltd, Mindtree and Piramal Enterprises, which have merged or delisted.
- **Joint calls:** ACC and Ambuja Cements held shared calls, so some of their transcripts are the
  same text and are not independent observations.
- **Sites that refuse downloads:** Apollo Hospitals, Dr. Reddy's, Hindustan Unilever, Bajaj Finserv
  and IndusInd Bank. Their missing transcripts are left out.
- **Insurers' results** are filed in a different format, so most have no growth figures.
- **Speaker roles** are checked against each speaker's other calls (`parse/reconcile.py`). An analyst
  misread in three or more calls of one company is not caught.
