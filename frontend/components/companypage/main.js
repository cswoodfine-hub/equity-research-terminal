// One folder, four pages: Python's `page` arg says which this frame draws.
import {start} from "./frame.js";
import * as price from "./price.js";
import * as insights from "./insights.js";
import * as cohort from "./cohort.js";

const PAGES = {price, insights, themes: cohort, runway: cohort};
let page = null;
start({
  render(args) { page = PAGES[args.page]; page.render(args); },
  layout() { page?.layout(); },
  stackedHeight: true,
});
