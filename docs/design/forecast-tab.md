# Forecast tab, as built

One screen for the company and a card over it for an asset, 29 December 2026 (`frontend/components/forecasttab`). It keeps the original's charts, colours and choices, which `forecast-tab-layout.md` describes, and puts its two views and eight pop-ups on one page in the style of the Key insights and Universe tabs.

## The page

It is fixed to the window: nothing scrolls up, down or sideways, at any size of computer or iPad window. Type runs from 11 to 15.5px with the window, and a window too small for the page (under about 1140 by 600 pixels of page) gets the whole page smaller. A window taller than it is wide puts the chart and the assets across it and the value beside the rest. Where the range has more rows than room it shows the main ones and says how many of how many. Only a phone stacks the panels and scrolls. The long lists scroll inside their own box.

| Panel | Holds |
|---|---|
| The call | the rating, the Novatalis 12-month target, the forecast in two sentences, value, price, analysts' target, how much of sales is forecast, how much rests on judgement or on analysts' figures, the next event |
| Company over time | sales, profit, cash, where the cash went, costs, R&D and capex by year; split by source, phase or product; at our odds or if all succeed; a year at a time or as a running total. Under it growth, margin and what loses exclusivity |
| Assets | a row an asset: value, sales path, sales last year and in the year picked on the chart, peak, odds, exclusivity, next event, evidence. Also over time, or as two measures against each other |
| What a share is worth | the steps from marketed products to the value, by source, disease or evidence |
| What the price needs | the inputs that would each, alone, bring the value to the price, nearest first, and what is left where an asset or a group fails |
| Fair value range | each way of reading the value, against the price and the Novatalis value today |

Longer lists (guidance and analysts, trial costs, all assets, assets with no forecast, notes, the inputs, how each range is built, Medicare prices) drop down over their own column. A company with one or two assets shows what the larger one's forecast rests on under its rows.

## An asset's card

A click on an asset opens it over the whole window, with one control, Close. Escape and a click outside close it too.

- Its forecast by year, with the sliders the page before had. A moved slider is worked out by the terminal and drawn as a line over our own case, with the value a share it comes to.
- From cash to value: the steps end on the figure the page shows for the asset.
- What moves it, the next gate, and what sets its sales.
- Inputs and sources with links, profit by year, sensitivity, the next gate's detail, Medicare, every change since the first inputs, and the workings.
- Edit an input, and the Excel workbook. Both use what the page before used.

## Rules

- No figure is worked out on the page beyond arithmetic on figures shown beside each other. `forecast_tab_view.py` says where that is.
- A read still running says so in its panel and fills in by itself. One that failed says that instead. Neither is shown as "nothing on file".
- A year's figure stands under its own year. Casgevy's forecast shows two past years with no profit line, so its lines are set back by two.
- This year's bar leaves out products whose own forecast opens next year. Their latest annual pace is drawn on top as a dashed cap, named as such.
- An event whose day has gone by is never the next one.
- Values a share are in dollars. Sales are in the company's own currency.
- Our value is labelled "Novatalis"; products are "Marketed" or "Pipeline". Nothing on the page says how far our values have moved lately; the change log is a tab of the asset's card.

## What stands behind it

`ER_FORECAST_PAGE=0` draws the page before this one. It is also drawn where a company has no company forecast and where this page cannot be built, with the reason in the log. An asset with no forecast yet and the peer multiples open the cards they always did.
