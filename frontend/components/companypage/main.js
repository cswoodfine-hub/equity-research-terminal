// One folder, two pages: Python's `page` arg says which this frame draws.
import {start} from "./frame.js";
import * as price from "./price.js";
import * as insights from "./insights.js";

const PAGES = {price, insights};
let page = null;
start({
  render(args) { page = PAGES[args.page]; page.render(args); },
  layout() { page?.layout(); },
  stackedHeight: true,
});
