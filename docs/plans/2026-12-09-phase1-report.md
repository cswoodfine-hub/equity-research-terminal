# Phase 1 backfill: the batch of 2026-12-09

Plan: docs/plans/2026-12-09-nothing-unaccounted.md. Backup before the write: book/backups/pre-phase1-20261209T192656.db.

482 items read (193 results, 289 gates). 104 changes written, 0 mismatches against the dry run; 133 already priced or no target; 179 gates checked with nothing to change; 54 held for review.

## Odds changes (12)

| id | ticker | asset | indication | new odds | rule | per share before, after |
|---|---|---|---|---|---|---|
| R1569:step_odds | AMGN | Dazodalibep | asset | 0.941 | Immunology and inflammation,Filed,0.941,n(LOA)=202,"NDA/BLA  | 433.63, 433.63 |
| R1068:step_odds | AXSM | Symbravo | asset | 1.0 | approved: FDA 2025-01-30 NDA215431 | 164.45, 164.45 |
| R1176:step_odds | AZN | Etcamah | asset | 1.0 | approved: FDA 2026-09-04 NDA220359 | 175.58, 175.94 |
| R15:layer_odds | GSK | Jemperli | Rectal Neoplasms | 1.0 | approved: FDA 2026-10-19 BLA761174 | 72.77, 72.77 |
| R566:layer_odds | IONS | Tryngolza (Autoinjector) | Hypertriglyceridemia | 1.0 | approved: FDA 2026-06-24 NDA218614 (efficacy supplement 4 in | 38.54, 38.54 |
| R1217:step_odds | IONS | Sefaxersen (RO7434656) | asset | 0.906 | Renal and hepatic,Filed,0.906,"n(LOA)=1,453","all indication | 38.54, 38.54 |
| R1553:layer_odds | LLY | Omvoh | Pediatric ulcerative colitis | 0.906 | All indications,Filed,0.906,"n(LOA)=1,453","NDA/BLA to appro | 637.68, 637.68 |
| R1607:layer_odds | LLY | Retatrutide | Diabetes Mellitus, Type 2 | 0.875 | Metabolic,Filed,0.875,n(LOA)=48,"NDA/BLA to approval" | 637.68, 637.68 |
| R129:step_odds | NVO | Etavopivat | asset | 0.931 | Haematology,Filed,0.931,n(LOA)=72,"NDA/BLA to approval" | 53.30, 53.30 |
| R1664:layer_odds | NVO | CagriSema | Diabetes Mellitus, Type 2 | 0.875 | Metabolic,Filed,0.875,n(LOA)=48,"NDA/BLA to approval" | 53.30, 53.30 |
| R304:step_odds | NVS | ITVISMA | asset | 1.0 | approved: FDA 2025-11-24 BLA125856 | 181.72, 181.72 |
| R1586:layer_odds | PFE | Litfulo | Vitiligo | 0.941 | Immunology and inflammation,Filed,0.941,n(LOA)=202,"NDA/BLA  | 26.58, 26.60 |

## Gate closes (92), value neutral: the stepper records nil on each

| id | ticker | catalyst | outcome | announced | source |
|---|---|---|---|---|---|
| G1307 | ABBV | Phase 3, Qulipta | met | 2026-09-10 | https://news.abbvie.com/2026-09-10-AbbVie-Extends-Migraine-Leadership-with-Positive-Phase-3-Atogepant-Results-in-Menstrual-Migraine |
| G1738 | ABBV | Phase 3, Rinvoq | met | 2026-04-15 | https://pubmed.ncbi.nlm.nih.gov/41991443/ |
| G1564 | ABBV | Phase 2, A Study Evaluating APG777 in Atopic Dermatitis | met | 2026-05-27 | https://www.sec.gov/Archives/edgar/data/1974640/000110465926066572/tm2615568d1_8k.htm |
| R1569 | AMGN | Phase 3, A Study to Evaluate the Efficacy and Safety of Dazodalibep in | met | 2026-09-22 | https://investors.amgen.com/news-releases/news-release-details/amgen-announces-positive-topline-phase-3-results-dazodalibep |
| G1315 | AMGN | Phase 3, Tepezza | met | 2026-04-06 | https://www.amgen.com/newsroom/press-releases/2026/04/amgen-announces-positive-topline-phase-3-results-for-subcutaneous-tepezza-in-adults-living-with-moderate-to-severe-active-thyroid-eye-disease |
| R1581 | ARWR | Phase 3, Redemplo | met | 2026-08-30 | https://ir.arrowheadpharma.com/news-releases/news-release-details/arrowhead-pharmaceuticals-presents-phase-3-shasta-3-and-shasta-4 |
| G1744 | ARWR | Phase 3, Redemplo | met | 2026-08-30 | https://ir.arrowheadpharma.com/news-releases/news-release-details/arrowhead-pharmaceuticals-presents-phase-3-shasta-3-and-shasta-4 |
| G1675 | AXSM | Phase 3, A Study of Zanidatamab in Combination With Chemotherapy Plus  | met | 2026-11-02 | https://www.sec.gov/Archives/edgar/data/1232524/000123252426000056/a3q26earningsrelease.htm |
| R343 | AZN | Phase 3, AZD0901 Compared With Investigator's Choice of Therapy in Par | met | 2026-07-27 | https://www.sec.gov/Archives/edgar/data/901832/000165495426006895/a9459n.htm |
| R1504 | AZN | Phase 3, Safety and Efficacy of ALXN1720 in Adults With Generalized My | met | 2026-11-16 | https://www.sec.gov/Archives/edgar/data/901832/000165495426009808/a2301d.htm |
| G1322 | AZN | Phase 3, Imfinzi | met | 2025-03-07 | https://www.astrazeneca.com/content/astraz/media-centre/press-releases/2025/imfinzi-improved-efs-in-early-stage-gastric-cancer.html |
| G1579 | AZN | Phase 3, Imcivree | met | 2025-04-07 | https://www.sec.gov/Archives/edgar/data/1649904/000155837025004507/rytm-20250407xex99d1.htm |
| G1684 | AZN | Phase 3, A Study to Evaluate the Efficacy and Safety of CAEL-101 in Pa | missed | 2025-07-16 | https://www.sec.gov/Archives/edgar/data/901832/000165495425008111/a2015r.htm |
| G1677 | AZN | Phase 3, A Study to Evaluate the Efficacy and Safety of CAEL-101 in Pa | missed | 2025-07-16 | https://www.sec.gov/Archives/edgar/data/901832/000165495425008111/a2015r.htm |
| G1793 | AZN | Phase 3, Enhertu | met | 2025-09-29 | https://www.sec.gov/Archives/edgar/data/901832/000165495425011177/a1100b.htm |
| G1690 | AZN | Phase 3, Phase 3 Study of ALXN1850 Versus Placebo in Adolescent and Ad | missed | 2026-03-31 | https://www.sec.gov/Archives/edgar/data/901832/000165495426003013/a7230y.htm |
| G1680 | AZN | Phase 3, Strensiq | met | 2026-03-31 | https://www.sec.gov/Archives/edgar/data/901832/000165495426003013/a7230y.htm |
| G1332 | AZN | Phase 3, Savolitinib Plus Durvalumab Versus Sunitinib and Durvalumab M | missed | 2026-04-29 | https://www.sec.gov/Archives/edgar/data/901832/000165495426004047/a2999c.htm |
| G1685 | AZN | Phase 3, Ultomiris | met | 2026-04-21 | https://www.sec.gov/Archives/edgar/data/901832/000165495426003757/a2016b.htm |
| G1683 | AZN | Phase 3, Phase 3 Study of ALXN1850 in Treatment-Naïve Pediatric Partic | met | 2026-03-31 | https://www.sec.gov/Archives/edgar/data/901832/000165495426003013/a7230y.htm |
| G1345 | AZN | Phase 3, Truqap | missed | 2025-04-29 | https://www.sec.gov/Archives/edgar/data/901832/000165495425004742/a5133g.htm |
| G1356 | AZN | Phase 3, Truqap | missed | 2024-06-18 | https://www.sec.gov/Archives/edgar/data/901832/000165495424007869/a8461s.htm |
| G1349 | AZN | Phase 3, Imfinzi | met | 2026-07-27 | https://www.sec.gov/Archives/edgar/data/901832/000110465926086846/azn-20260630x6k.htm |
| G1338 | AZN | Phase 3, Enhertu | met | 2026-08-17 | https://www.sec.gov/Archives/edgar/data/901832/000165495426007681/a8443q.htm |
| G1691 | AZN | Phase 3, Ultomiris | met | 2026-07-27 | https://www.sec.gov/Archives/edgar/data/901832/000110465926086846/azn-20260630x6k.htm |
| G1350 | AZN | Phase 3, Lynparza | met | 2026-10-30 | https://www.sec.gov/Archives/edgar/data/901832/000165495426009256/a0835b.htm |
| G1798 | AZN | Phase 3, Enhertu | met | 2025-03-03 | https://www.daiichisankyo.com/files/news/pressrelease/pdf/202503/20250303_E.pdf |
| G1360 | BIIB | Phase 2, A Study to Learn About the Safety of Diranersen (BIIB080) Inj | missed | 2026-05-14 | https://www.biospace.com/press-releases/topline-results-from-phase-2-celia-study-of-diranersen-biib080-first-study-to-show-reduction-in-tau-pathology-and-cognitive-benefit-in-patients-with-early-alzheimers-disease |
| G1692 | BMY | Phase 3, An Efficacy and Safety Study of Luspatercept (ACE-536) Versus | missed | 2025-07-18 | https://news.bms.com/news/details/2025/Bristol-Myers-Squibb-Announces-Topline-Results-from-Phase-3-INDEPENDENCE-Trial-for-Reblozyl-luspatercept-aamt-in-Adult-Patients-with-Myelofibrosis-Associated-Anemia/default.aspx |
| G1370 | BMY | Phase 3, Camzyos | met | 2026-01-12 | https://news.bms.com/news/corporate-financial/2026/Bristol-Myers-Squibb-Announces-Positive-Topline-Results-from-Phase-3-SCOUT-HCM-Trial-Evaluating-Camzyos-mavacamten-in-Adolescents-with-Symptomatic-Obstructive-Hypertrophic-Cardiomyopathy-oHCM/default.aspx |
| G1703 | BMY | Phase 3, Krazati | missed | 2026-07-07 | https://www.onclive.com/view/adagrasib-plus-cetuximab-misses-os-pfs-end-points-in-pretreated-kras-g12c-mutated-crc |
| G1752 | BMY | Phase 3, Opdivo | met | 2024-03-19 | https://www.biospace.com/bristol-myers-squibb-announces-checkmate-9dw-trial-evaluating-opdivo-nivolumab-plus-yervoy-ipilimumab-meets-primary-endpoint-of-overall-survival-for-the-first-line-treatment-of-advanced-hepatocellular-carcinoma |
| G1381 | GILD | Phase 2, Study of GS-1427 in Participants With Moderately to Severely  | met | 2026-10-29 | https://www.gilead.com/news/news-details/2026/gilead-sciences-announces-third-quarter-2026-financial-results |
| G1391 | GILD | Phase 2, Sunlenca | met | 2026-11-06 | https://www.gilead.com/news/news-details/2026/new-data-show-twice-yearly-lenacapavir-achieved-nearly-twice-the-one-year-persistence-of-daily-oral-ftdf-in-hiv-prevention |
| G347 | GILD | Phase 3, Trodelvy | met | 2024-10-01 | https://pubmed.ncbi.nlm.nih.gov/39354196/ |
| R17 | GSK | Phase 3, ARTEMIS-008：HS-20093 Compared With Topotecan in Subjects With | met | 2026-07-10 | https://www.sec.gov/Archives/edgar/data/1131399/000165495426006601/a9298l.htm |
| R741 | GSK | Phase 3, Study of HS-20093 Versus Gemcitabine in Combination With Doce | met | 2026-07-28 | https://www.sec.gov/Archives/edgar/data/1131399/000165495426006951/a1904o.htm |
| R1356 | GSK | Jemperli PDUFA, dMMR/MSI-H locally advanced rectal cancer | met | 2026-10-19 | /Users/fairmileintern/Library/Application Support/NovatalisLens/phase1/docs/0001654954_26_009036.txt |
| G1707 | GSK | Phase 3, Tivicay | met | 2026-07-27 | https://www.gsk.com/en-gb/media/press-releases/viiv-healthcare-s-2-drug-regimen-dovato-is-as-effective-as-3-drug-regimen-biktarvy-in-first-of-its-kind-head-to-head-study-in-treatment-naive-adults-living-with-hiv/ |
| G1757 | GSK | Phase 2, A Study to Evaluate the Immune Response and Safety of an Infl | met | 2026-09-01 | https://www.sec.gov/Archives/edgar/data/1131399/000165495426007998/a7703s.htm |
| G1397 | INCY | Phase 3, A Study to Evaluate the Efficacy and Safety Study of Povorcit | met | 2026-12-03 | https://www.dermatologytimes.com/view/phase-3-povorcitinib-trials-meet-primary-endpoints-in-prurigo-nodularis |
| G1395 | INCY | Phase 3, A Study to Evaluate the Efficacy and Safety Study of Povorcit | met | 2026-12-03 | https://www.dermatologytimes.com/view/phase-3-povorcitinib-trials-meet-primary-endpoints-in-prurigo-nodularis |
| R1579 | IONS | Phase 3, Assessing the Impact of Lipoprotein (a) Lowering With Pelacar | missed | 2026-09-04 | /Users/fairmileintern/Library/Application Support/NovatalisLens/phase1/docs/news_1729.txt |
| G1413 | IONS | Phase 3, Zanvastro | met | 2025-09-22 | https://www.sec.gov/Archives/edgar/data/874015/000114036125035634/ef20055880_8k.htm |
| R1639 | JNJ | Phase 3, Balversa | met | 2026-12-03 | /Users/fairmileintern/Library/Application Support/NovatalisLens/phase1/docs/news_6899.txt |
| G1414 | JNJ | Phase 3, Darzalex | met | 2025-10-16 | https://www.jnj.com/media-center/press-releases/tecvayli-plus-darzalex-faspro-combination-regimen-significantly-improves-progression-free-survival-and-overall-survival-versus-standard-of-care |
| G1426 | JNJ | Phase 3, Tecvayli | met | 2026-01-14 | https://www.jnj.com/media-center/press-releases/tecvayli-monotherapy-demonstrates-superior-progression-free-and-overall-survival-versus-standard-of-care-as-early-as-first-relapse-in-patients-with-multiple-myeloma-predominantly-refractory-to-anti-cd38-therapy-and-lenalidomide |
| G1421 | JNJ | Phase 3, Icotyde | met | 2026-11-07 | https://www.jnj.com/media-center/press-releases/johnson-johnson-announces-icotyde-icotrokinra-delivers-significant-improvement-in-psoriatic-arthritis-disease-activity-among-biologic-naive-patients-with-once-daily-targeted-oral-peptide |
| G1424 | JNJ | Phase 3, Talvey | met | 2026-07-23 | https://www.jnj.com/media-center/press-releases/tecvayli-talvey-reduced-the-risk-of-disease-progression-or-death-by-89-and-the-risk-of-death-by-62-in-earlier-line-relapsed-refractory-multiple-myeloma |
| G994 | JNJ | Phase 3, Erleada | met | 2026-05-31 | https://s203.q4cdn.com/636242992/files/doc_news/Johnson--Johnsons-Phase-3-prostate-cancer-study-shows-ERLEADA-apalutamide-before-and-after-surgery-significantly-reduces-risk-of-meta-JK08F.pdf |
| G1725 | LLY | Phase 3, Jaypirca | met | 2025-09-08 | https://www.prnewswire.com/news-releases/lillys-jaypirca-pirtobrutinib-the-first-and-only-approved-non-covalent-reversible-btk-inhibitor-significantly-improved-progression-free-survival-in-patients-with-treatment-naive-cllsll-302548399.html |
| G1438 | LLY | Phase 3, Retevmo | met | 2026-02-16 | https://www.prnewswire.com/news-releases/lillys-retevmo-selpercatinib-delivers-substantial-event-free-survival-benefit-as-an-adjuvant-therapy-in-early-stage-ret-fusion-positive-lung-cancer-302687923.html |
| G1433 | LLY | Phase 3, Ebglyss | met | 2026-03-16 | https://www.prnewswire.com/news-releases/lillys-ebglyss-lebrikizumab-lbkz-is-the-first-and-only-selective-il-13-inhibitor-to-deliver-positive-phase-3-outcomes-in-patients-aged-six-months-to-18-years-with-moderate-to-severe-atopic-dermatitis-302714000.html |
| G1728 | LLY | Phase 3, Jaypirca | met | 2026-04-13 | https://www.prnewswire.com/news-releases/lillys-jaypirca-pirtobrutinib-significantly-extended-progression-free-survival-when-added-to-a-venetoclax-time-limited-regimen-in-patients-with-previously-treated-cllsll-302739912.html |
| G1434 | LLY | Phase 3, Zepbound | met | 2026-11-15 | https://pubmed.ncbi.nlm.nih.gov/43035096/ |
| G1761 | LLY | Phase 3, A Study of Retatrutide (LY3437943) in Participants With Type  | met | 2026-07-23 | https://www.prnewswire.com/news-releases/lillys-triple-agonist-retatrutide-successful-in-two-additional-phase-3-obesity-trials-delivering-significant-improvements-in-weight-and-a1c-302832674.html |
| G1759 | LLY | Phase 2, A Study to Investigate Weight Management With LY3841136 and T | met | 2026-09-30 | https://www.prnewswire.com/news-releases/lillys-eloratzp-combination-of-eloralintide-and-tirzepatide-delivered-greater-weight-loss-and-a1c-reduction-vs-tirzepatide-15-mg-in-adults-with-obesity-and-type-2-diabetes-302894480.html |
| G1454 | MRK | Phase 3, Welireg | met | 2025-10-28 | https://s2.q4cdn.com/584635680/files/doc_news/Merck-Announces-KEYTRUDA-pembrolizumab-Plus-WELIREG-belzutifan-Met-Primary-Endpoint-of-Disease-Free-Survival-DFS-in-Certain-Patients--8VRDG.pdf |
| G1447 | MRK | Phase 3, Idvynso | met | 2026-02-25 | https://pubmed.ncbi.nlm.nih.gov/41763226/ |
| G1453 | MRK | Phase 3, Keytruda | met | 2025-12-16 | https://www.sec.gov/Archives/edgar/data/310158/000110465926009495/tm264564d1_ex99-1.htm |
| G1457 | MRK | Phase 3, Welireg | met | 2025-10-30 | https://www.sec.gov/Archives/edgar/data/310158/000110465925103974/tm2529620d1_8k.htm |
| G1459 | MRK | Phase 3, Keytruda | missed | 2026-04-21 | https://www.sec.gov/Archives/edgar/data/310158/000162828026029802/mrk-20260331.htm |
| G1566 | MRK | Phase 2, Phase 2 Safety and Efficacy Study of Tulisokibart (MK-7240/PR | missed | 2026-08-04 | https://www.sec.gov/Archives/edgar/data/310158/000110465926090045/tm2621496d1_8k.htm |
| G1174 | MRK | Phase 3, Keytruda | missed | 2024-09-14 | https://pubmed.ncbi.nlm.nih.gov/39284383/ |
| G1765 | MRNA | Phase 3, mresvia | met | 2024-09-12 | https://www.biospace.com/press-releases/moderna-r-d-day-highlights-progress-and-strategic-priorities |
| R1514 | NVO | Phase 3, ZEUS - A Research Study to Look at How Ziltivekimab Works Com | missed | 2026-11-04 | https://www.sec.gov/Archives/edgar/data/353278/000162828026069805/caq32026.htm |
| G1767 | NVO | Phase 3, A Research Study to See How Much CagriSema Lowers Blood Sugar | met | 2026-09-21 | https://www.stocktitan.net/news/NVO/novo-s-cagri-sema-delivers-superior-weight-loss-versus-tirzepatide-luzc9kpilblh.html |
| R1167 | NVS | Phase 3, Global Study of Del-desiran for the Treatment of DM1 | missed | 2026-09-08 | /Users/fairmileintern/Library/Application Support/NovatalisLens/phase1/docs/0001171843_26_005908.txt |
| G1472 | NVS | Phase 3, Rhapsido | met | 2026-02-18 | https://www.novartis.com/news/media-releases/novartis-remibrutinib-first-therapy-achieve-phase-iii-primary-endpoint-chronic-inducible-urticaria-cindu |
| G1607 | NVS | Phase 3, Leqvio | met | 2026-11-23 | https://www.novartis.com/news/media-releases/twice-yearly-leqvio-inclisiran-reduced-cardiovascular-event-risk-first-outcomes-study-sirna-therapy-ascvd |
| R1279 | PCVX | Phase 3, Safety, Tolerability, and Immunogenicity of VAX-31 in Adults  | met | 2026-10-05 | /Users/fairmileintern/Library/Application Support/NovatalisLens/phase1/docs/0001193125_26_413168.txt |
| R1586 | PFE | Phase 3, Litfulo | met | 2026-07-30 | /Users/fairmileintern/Library/Application Support/NovatalisLens/phase1/docs/news_3603.txt |
| G1494 | PFE | Phase 2, A Study to Learn About the Study Medicine Called PF-07220060  | met | 2026-03-17 | https://s206.q4cdn.com/795948973/files/doc_news/Pfizer-Announces-Positive-Topline-Phase-2-Results-for-Next-Generation-CDK4-Inhibitor-Atirmociclib-in-Second-Line-Metastatic-Breast-Ca-7Z2D9.pdf |
| G1499 | PFE | Phase 2, A Phase 2b Study to Evaluate the Efficacy and Safety of Once- | met | 2026-02-03 | https://s206.q4cdn.com/795948973/files/doc_news/Pfizers-Ultra-Long-Acting-Injectable-GLP-1-RA-Shows-Robust-and-Continued-Weight-Loss-with-Monthly-Dosing-in-Phase-2b-Trial-2026.pdf |
| G1496 | PFE | Phase 3, Elrexfio | met | 2026-04-29 | https://s206.q4cdn.com/795948973/files/doc_news/Pfizers-ELREXFIO-Significantly-Improves-Progression-Free-Survival-for-Double-Class-Exposed-Patients-with-Relapsed-or-Refractory-Multi-YHYQW.pdf |
| G1490 | PFE | Phase 3, Elrexfio | met | 2026-10-27 | https://www.biospace.com/press-releases/pfizers-elrexfio-outperforms-standard-regimens-and-meets-primary-endpoint-in-phase-3-study-in-relapsed-or-refractory-multiple-myeloma |
| G1263 | PFE | Phase 2, A Study To Learn About Two Study Medicines (PF-07275315 And P | met | 2026-10-01 | https://www.biospace.com/press-releases/pfizers-tilrekimig-shows-significant-skin-clearance-in-phase-2-atopic-dermatitis-study |
| R1297 | RARE | Phase 2/3, Setrusumab vs Placebo for Osteogenesis Imperfecta | missed | 2025-12-29 | https://www.sec.gov/Archives/edgar/data/1515673/000119312525332422/rare-20251229.htm |
| G1608 | ROG | Phase 3, Tecentriq | missed | 2026-09-01 | https://www.nature.com/articles/s41591-026-04565-6 |
| G1539 | ROG | Phase 3, Tecentriq | missed | 2025-10-19 | https://s3.eu-central-1.amazonaws.com/m-anage.com.storage.esmo/static/esmo2025_abstracts/LBA50.html.pdf |
| G1731 | ROG | Phase 3, Wilserdly | met | 2025-09-22 | https://www.roche.com/media/releases/med-cor-2025-09-22 |
| G1519 | ROG | Phase 3, Enspryng | met | 2026-04-21 | https://www.roche.com/media/releases/med-cor-2026-04-21b |
| G1522 | ROG | Phase 3, Gazyva | met | 2026-02-16 | https://www.roche.com/media/releases/med-cor-2026-02-16 |
| G1530 | ROG | Phase 3, Lunsumio Velo | met | 2026-09-17 | https://www.roche.com/media/releases/med-cor-2026-09-17 |
| G1734 | ROG | Phase 3, A Study to Evaluate Astegolimab in Participants With Chronic  | missed | 2025-07-21 | https://www.roche.com/media/releases/med-cor-2025-07-21 |
| G1524 | ROG | Phase 2, GENERATION HD2. A Study to Evaluate the Safety, Biomarkers, a | missed | 2026-07-09 | https://en.hdbuzz.net/wp-content/uploads/2026/07/Roche-GENERATION-HD2-_-POINT-HD-global-patient-community-letter-July2026.pdf |
| G1776 | ROG | Phase 3, Tecentriq | missed | 2026-08-21 | https://doi.org/10.1016/j.annonc.2026.07.413 |
| G1525 | ROG | Phase 2, A Study of Immune Checkpoint Inhibitor Combinations With Axit | missed | 2026-10-09 | https://doi.org/10.1016/j.esmoop.2026.108587 |
| G1543 | ROG | Phase 3, Tecentriq | missed | 2026-06-01 | https://doi.org/10.1200/JCO.2026.44.16_suppl.4002 |
| R447 | RVMD | Phase 3, Rasonque | met | 2026-04-13 | /Users/fairmileintern/Library/Application Support/NovatalisLens/phase1/docs/0001193125_26_152039.txt |
| G1779 | SNY | Phase 3, Dupixent | missed | 2026-07-30 | https://www.sec.gov/Archives/edgar/data/1121404/000112140426000008/pressreleaseq22026english.htm |
| G1780 | SNY | Phase 3, Dupixent | missed | 2026-07-30 | https://www.sec.gov/Archives/edgar/data/1121404/000112140426000008/pressreleaseq22026english.htm |

## Held for review

| id | ticker | why |
|---|---|---|
| R1694 | ALNY | the research held it: KARDIA-3 (Phase 2, hypertension) missed its multiplicity-controlled primary endpoint, but the company did not stop: the same release says it will advance zilebe |
| G1567 | ARCT | finding hold: Arcturus reported interim, not final, Phase 2 results on 23 Sep 2026 and says the study is ongoing and will be amended to add ARCT-2601 (dosing Q1 2027), and ne |
| R816 | AXSM | the research held it: The same release (exhibit 99.1, axsm-ex99_1.htm) reports ACCORD-2 met and ADVANCE-2 missed: 'The ADVANCE-2 Phase 3 trial did not demonstrate statistical signifi |
| R763 | AXSM | the research held it: The 8-K names the study: 'its FOCUS ... Phase 3 trial of the Company’s solriamfetol product in attention deficit hyperactivity disorder achieved its primary and |
| R184 | AZN | the second read found other results in the release: ['latify', 'bax24']: The company itself calls BaxAsia a supportive Phase III in hypertension, and it has no gate on the calendar. Baxfendy has been approved since 2026-05-15 and car |
| R99 | AZN | the research held it: SERENA-6 met, and the asset is now approved (approvals table: FDA 2026-09-04, NDA220359; label row cited in base_pool_overlap_pct), yet the engine still applies |
| R1124 | AZN | the research held it: The gate is already closed as missed, and volrustomig has no stated pos row to step: its odds come from the engine. The release says AstraZeneca is discontinuin |
| R1518 | AZN | the second read found other results in the release: ['crossing', 'dellphi305', 'evolvelung02', 'awake', 'sanovo', 'saffron', 'serena4', 'monoola1']: The stored doc is the 9M and Q3 2026 results filing of 2026-10-30. The topline came out on 17 August 2026 (AstraZeneca release enhertu-improved-pfs-in-1l-her2m- |
| G1354 | AZN | finding hold: ORCHARD is an exploratory Phase 2 platform with descriptive single-arm modules, so it has no single met or missed readout, and I could not open a primary docume |
| R1681 | BAYN | the research held it: FIND-CKD met in non-diabetic CKD (sNDA accepted by FDA per Bayer 2026-10-08, not approved), but the book has no layer for that indication and pos_by_area.csv ha |
| R1647 | BIIB | the research held it: The release reports three studies with different outcomes: AMETHYST met in CLE (a layer; the lead indication is SLE) while the same release says the primary end |
| R1610 | BMY | the research held it: The release reports two studies with different outcomes: SLE-1 met, and for SLE-2 the release says "the primary endpoint was not met due to a higher placebo res |
| R446 | BNTX | the quote is not in the stored document: The Phase 2 cohort of the Phase 1/2a trial NCT05150691 met its ORR endpoint in endometrial cancer, the lead indication; the asset's odds already sit on the Onco |
| G1568 | CRBU | finding hold: ANTLER is a single-arm Phase 1 whose data the company called durable (EHA 2026) but without a stated primary endpoint verdict, and on 2026-10-06 Caribou said it |
| G1382 | GILD | finding hold: TROPiCS-03 is a multi-cohort single-arm basket study whose registry results are posted by cohort, and no company sentence states it met or missed; with no quota |
| R1611 | GSK | the research held it: OCEAN (NCT05263934) met and gate 1402 already reads met, but the book models no EGPA layer for Exdensur, so no odds row is there to step; adding one, with filin |
| R366 | IONS | a step proposed on odds said to be priced already: The 8-K announces FDA approval of TRYNGOLZA in sHTG on the CORE and CORE2 results, which the book has already stepped to Filed; the Hypertriglyceridemia layer i |
| G1427 | JNJ | finding hold: SunRISe-1 is a single-arm study with no hypothesis test, and no release says it met or missed; the 2026-12-02 release gives descriptive Cohort 4 data (24-month  |
| G1422 | JNJ | finding hold: Phase 2b results were announced on 2026-05-05, but the release never says the primary endpoint was met or missed: JNJ-4804 beat golimumab and was only numerical |
| G1418 | JNJ | finding hold: Phase 2b results were announced on 2026-05-05, but the release gives no met or missed statement on the co-primary endpoints: JNJ-4804 was higher than golimumab  |
| G1624 | LLY | finding hold: Curevo's own release names NCT05304351 and states all primary endpoints met, but that was January 2024 on 876 participants, while the registry now shows 1,516 e |
| R1528 | MRK | the research held it: Gate 1462 (NCT06356311) is already closed met by hand on 2026-11-23, so no gate action. The book carries no gastric or gastroesophageal indication for sac-TMT ( |
| G1799 | MRK | finding hold: IDeate-Lung01 is a single-arm Phase 2 whose data supported a BLA that Merck has since withdrawn because the FDA said the data do not support accelerated approva |
| G1456 | MRK | finding hold: The registry's posted primary result is BICR objective response, 45.0% for pembrolizumab/quavonlimab against 29.5% for pembrolizumab in cohort A, a difference o |
| G1451 | MRK | finding hold: LYNK-002 is a single-arm tumour-agnostic basket; the registry posts BICR response rates (16.3% in BRCA1/2-mutated, 8.9% and 8.6% in the HRD and other HRR cohort |
| G1452 | MRK | finding hold: Trade press reports KEYNOTE-B49 met its PFS primary endpoint (PD-L1 CPS 1 or more) at ESMO 2026 abstract LBA51 with no overall survival benefit, but no company  |
| R175 | NVO | the research held it: REDEFINE 4 missed non-inferiority to tirzepatide, but the filing rests on REDEFINE 1 and 2 and the company states no stop, so a miss without a stated stop is he |
| R1101 | NVO | the second read found other results in the release: ['hibiscus', 'reimagine4', 'nct04624659']: ZEUS missed its primary endpoint, so its unknown gate 1768 closes missed; the odds need no step because ZEUS's cardiovascular and kidney disease population is n |
| R1629 | NVS | the research held it: Split result: the same release says RECHARGE-1 "did not meet its primary endpoint" while RECHARGE-2 met, and Novartis only plans to review the data with regulat |
| R1642 | NVS | the reads disagree on ['astrals', 'nct06643481']: The registry says ASTRALS was terminated for missing its primary objective, and the Q3 report states the ALS project discontinued after the Phase 2 readout; AST |
| R1602 | PFE | the reads name different studies: The stored text is only the headline sentence; Pfizer's own release (https://s206.q4cdn.com/795948973/files/doc_news/Pfizer-Announces-Positive-Topline-Phase-2-R |
| G1492 | PFE | finding hold: VERITAC-2 has two primary populations with different outcomes: the same 8-K says "The trial did not reach statistical significance in improvement in PFS in the  |
| R1545 | ROG | the quote is not in the stored document: The release names IMAgINATION (NCT05797610) and states its 37-week proteinuria primary endpoint was met at an interim analysis; gate 1201 is already closed met  |
| G1533 | ROG | finding hold: A single-arm paediatric study whose registry results post a 70.6% complete TMA response with no success threshold or statement that the endpoint was met, and no |
| G1544 | ROG | finding hold: A single-arm study whose registry results post a 59.5% complete TMA response with no success threshold or statement that the endpoint was met, and no company re |
| G1540 | ROG | second read says not_reported, first says missed: Chugai, the partner company, said on 28 September 2026 that the GYMINDA interim analysis made the weight-loss objective unlikely and that Roche will end all dev |
| R929 | SGMOQ | the research held it: AFFINE met per the stored 8-K, but the book has no stated odds row and no gate for asset 2926, so there is nothing to step or close. The program's later status  |
| R1247 | SMMT | the research held it: The readout behind gate 1549 has happened, but it is mixed: PFS met while the same filing says OS showed a positive trend "without achieving a statistically sig |
| R1237 | SMMT | the research held it: A met Phase 3 in biliary tract cancer, but the filing says it is a single-region study conducted in China and sponsored by Akeso, and the book values the US lin |
| G1549 | SMMT | finding hold: HARMONi has two primary endpoints and they split: PFS met (HR 0.52, p<0.00001) while OS was not statistically significant (HR 0.79, p=0.057), and the FDA later  |
| R206 | SNY | the research held it: The release reports SHORE met but COAST 2 'did not achieve statistical significance for the co-primary endpoints as assessed for the EU', so outcomes differ acr |
| R188 | SNY | a step proposed on odds said to be priced already: Both studies in the release are already closed on their gates and the readout already places pos at the NDA gate. But openFDA drugsfda shows NDA221144 (Infilbra |
| R131 | SNY | the research held it: One release reports three studies with different outcomes (AIRCULES and DUET met, VELVET missed in atopic dermatitis), so it is held. The asset's pos is placed  |
| R55 | SNY | the research held it: The release ties the met result to LEAP2MONO in type 3 Gaucher disease, whose gate is already closed met and whose odds rows already cite this release, so the r |
| G1558 | SNY | second read says not_reported, first says met: ESTUARY itself was positive, but in the same release Sanofi announced the discontinuation of amlitelimab in atopic dermatitis and a wind-down of ongoing studies |
| G1560 | SRPT | finding hold: Sarepta's filings say EMERGENE expression results were announced in October 2025 but no company document read states the primary endpoint was met; only trade pr |
| R762 | WVE | the quote is not in the stored document: The 48-week FORWARD-53 readout (NCT04906460, the asset's lead DMD exon 53 study) was positive, but the current pos row was written after it, names FORWARD-53 an |
| G1364 | BMRN | close with no announcement date:  |
| G1399 | INCY | close with no announcement date:  |
| R1634:layer_odds | ARGX | step 7: the change did not apply: ValueError: no indication named 'Multifocal Motor Neuropathy' |
| R1632:layer_odds | JNJ | step 6: no row (Gastroenterology Phase 3 chain, the cut the layer is already built on (data/pos_transitions.csv): area) in pos_by_area.csv |
| R1536:layer_odds | | held: orforglipron has no sleep apnoea layer; a pos row there would be an orphan |
| R991:step_odds | | nil: odds already 1.0 |
| R639:step_odds | | nil: odds already 1.0 |

## Audit (one in five, 21 items, independent reader)
18 correct, 2 wrong, 1 unsure (audit.json).
- G1381 GILD SWIFT: event date was the 2026-10-29 earnings release; first announced 2026-10-19. Corrected.
- G1608 ROG NSABP B-59: event date was the 2026-09-01 paper; presented at SABCS, December 2024. Corrected to 2024-12-13.
- G1543 ROG IMbrave251: "missed" looks right from secondary coverage; the cited abstract is behind a sign-in, so the quote is unconfirmed.
Both errors are dates, not outcomes: the research took the date of the document the book read, which can be later than the first announcement. About one close in ten may carry a late date; a date-only sweep of the 92 would settle it.

## Date check of the gate closes (74 not in the audit)

58 confirmed; 16 first announced earlier than the book's date. 13 corrected with a dated, quoted source (backup book/backups/pre-phase1-dates-*.db); 3 held. With the audit's 2, 15 of 91 checked closes carried a late date (one in six), every one the date of a later document (earnings release, congress, paper, filing) the book happened to read.

| id | catalyst | was | now |
|---|---|---|---|
| G1738 | 1738 | 2026-04-15 | 2025-10-20 |
| R1581 | 1746 | 2026-08-30 | 2026-07-22 |
| G1744 | 1744 | 2026-08-30 | 2026-07-22 |
| G1675 | 1675 | 2026-11-02 | 2025-11-17 |
| R1504 | 1687 | 2026-11-16 | 2025-07-24 |
| G1332 | 1332 | 2026-04-29 | 2026-03-05 |
| G1447 | 1447 | 2026-02-25 | 2025-11-19 |
| G1457 | 1457 | 2025-10-30 | 2025-10-28 |
| G1174 | 1174 | 2024-09-14 | 2024-05-09 |
| R1514 | 1768 | 2026-11-04 | 2026-07-31 |
| G1263 | 1263 | 2026-10-01 | 2026-03-09 |
| G1539 | 1539 | 2025-10-19 | 2025-07-24 |
| G1519 | 1519 | 2026-04-21 | 2026-01-29 |

Held, date left as it was:

- G1703: the 2026-05-01 report does not name KRYSTAL-10; the ESMO GI date (~2026-07-02) is unverified
- G1776: the 2025-04-24 report is paywalled; the ESMO 2025 date (~2025-10-17) is approximate
- G347: the outcome was seen only in search snippets; ESMO Asia 2023 (1-3 Dec 2023) is the likely date

## Batch 2 (2026-12-10): the held items, the conference leads, the new layers

The 57 held items were each decided by research with a second read on every write (no hold allowed), and the 56 open gates with conference abstracts (claude/readouts-gosset-leads) were re-read. 139 decisions written after a dry run with no mismatch (backup book/backups/pre-phase1-held-20261210T003110.db); then 312 ledger records for the batch 1 nils and checked gates, so the book itself holds every decision.

### Odds and gates written

| id | ticker | action | target | value | rule or why | per share |
|---|---|---|---|---|---|---|
| G1364 | BMRN | close_gate | 1364 Phase 3, Palynziq | met |  | 34.13 to 34.13 |
| G1399 | INCY | close_gate | 1399 Phase 3, Monjuvi | met |  | 126.75 to 126.75 |
| G1418 | JNJ | redate | 1418 Phase 2, Tremfya | 2026-05-05 |  |  |
| G1422 | JNJ | redate | 1422 Phase 2, Tremfya | 2026-05-05 |  |  |
| G1427 | JNJ | layer_odds | Inlexzo Urinary Bladder Neoplasms | 0.108 | Oncology,Phase 2,0.108,"n(LOA)=2,551","" | 214.50 to 214.12 |
| G1427 | JNJ | close_gate | 987 Phase 3, Inlexzo | missed |  | 214.12 to 214.12 |
| G1452 | MRK | close_gate | 1452 Phase 3, Keytruda | met | PFS in PD-L1 CPS 1 or more is the sole primary endpoint (OS is key sec | 201.35 to 201.35 |
| G1492 | PFE | close_gate | 1492 Phase 3, A Study to Learn About a New Me | met | split primary populations: ESR1m met, ITT missed. The companies filed  | 26.60 to 26.60 |
| G1492 | PFE | step_odds | vepdegestrant asset | 1.0 | approved: FDA 2026-05-01 NDA 219835 | 26.60 to 26.60 |
| G1540 | ROG | close_gate | 1540 Phase 2, A Study to Assess Efficacy, Saf | missed |  | 37.99 to 37.99 |
| G1540 | ROG | layer_odds | RO7204239 Obesity | 0.0 | stop: Chugai Pharmaceutical Co., Ltd. (TOKYO: 4519) announced today th | 37.99 to 37.99 |
| G1540 | ROG | layer_odds | RO7204239 Overweight | 0.0 | stop: Chugai Pharmaceutical Co., Ltd. (TOKYO: 4519) announced today th | 37.99 to 37.99 |
| G1540 | ROG | layer_odds | RO7204239 Diabetes Mellitus, Type 2 | 0.0 | stop: Chugai Pharmaceutical Co., Ltd. (TOKYO: 4519) announced today th | 37.99 to 37.99 |
| G1549 | SMMT | close_gate | 1549 Phase 3, Phase III Study of AK112 for NS | met | split dual primary: PFS met (HR 0.52, p<0.00001), OS not significant ( | 4.18 to 4.18 |
| G1558 | SNY | close_unknown | 1558 Phase 3, A Study to Evaluate the Treatme | 2026-07-24 | Sanofi stopped amlitelimab in atopic dermatitis on 2026-07-24 and will |  |
| G1558 | SNY | layer_odds | Amlitelimab Dermatitis, Atopic | 0.0 | stop: Sanofi today announced the discontinuation of clinical developme | 53.44 to 53.44 |
| G1560 | SRPT | close_gate | 1560 Phase 3, A Trial to Learn More About an  | met |  | 17.80 to 17.80 |
| G1568 | CRBU | step_odds | CB-010 asset | 0.0 | stop: today announced that it is exploring strategic alternatives to m |  |
| G1568 | CRBU | step_odds | CB-011 asset | 0.0 | stop: today announced that it is exploring strategic alternatives to m |  |
| G1624 | LLY | close_gate | 1624 Phase 2, Safety and Immunogenicity of CR | met |  | 637.68 to 637.68 |
| G1703 | BMY | redate | 1703 Phase 3, Krazati | 2026-07-02 |  |  |
| G1776 | ROG | redate | 1776 Phase 3, Tecentriq | 2025-04-24 |  |  |
| G1799 | MRK | layer_odds | Ifinatamab Deruxtecan Small Cell Lung Carcinoma | 0.439 | transitions: area,Oncology,p3_to_nda,0.477,495,Figure 2 p7 x area,Onco | 201.35 to 201.35 |
| R1124 | AZN | layer_odds | Volrustomig Carcinoma, Non-Small-Cell Lung | 0.108 | Oncology,Phase 2,0.108,"n(LOA)=2,551","" | 176.04 to 176.04 |
| R131 | SNY | layer_odds | Lunsekimig Asthma | 0.135 | Respiratory,Phase 2,0.135,n(LOA)=322,"" | 53.44 to 53.44 |
| R1545 | ROG | redate | 1201 Phase 3, A Study to Evaluate the Efficac | 2026-09-23 |  |  |
| R1632 | JNJ | layer_odds | Icotyde Crohn Disease | 0.519039 | transitions: area,Gastroenterology,p3_to_nda,0.571,35,Figure 2 p7 x ar | 214.12 to 214.18 |
| R1634 | ARGX | redate | 1320 Phase 3, A Study to Assess the Efficacy  | 2026-12-02 |  |  |
| R1642 | NVS | layer_odds | VHB937 Amyotrophic Lateral Sclerosis | 0.0 | stop: Project discontinued following PhII readout | 181.72 to 181.72 |
| R1642 | NVS | step_odds | VHB937 asset | 0.0 | stop: Project discontinued based on preplanned DMC assessment of bioma | 181.72 to 181.72 |
| R1642 | NVS | redate | 1481 Phase 2, A Clinical Trial to Learn About | 2026-10-27 |  |  |
| R1647 | BIIB | redate | 1359 Phase 3, A Study to Learn About the Safe | 2026-12-03 | gate 1359 (TOPAZ-1, NCT04895241) is closed missed with resolved_event_ |  |
| R188 | SNY | step_odds | Venglustat asset | 1.0 | approved: FDA 2026-11-18 NDA221144 | 53.44 to 53.44 |
| R206 | SNY | close_unknown | 914 Phase 3, A Study to Evaluate the Efficac | 2026-07-24 | AQUA (NCT06241118), an atopic dermatitis Phase 3, is being wound down  |  |
| R206 | SNY | close_unknown | 1646 Phase 2, Open Label, Long-term Study Eva | 2026-07-24 | ATLANTIS (NCT05769777), the single-arm open-label AD safety study, is  |  |
| R206 | SNY | close_unknown | 1618 Phase 2/3, Long-Term Safety and Efficacy | 2026-07-24 | RIVER-AD (NCT05492578), the AD long-term extension, is in the same win |  |
| R639 | IONS | layer_odds | Dawnzera (Autoinjector) Angioedemas, Hereditary | 1.0 | approved: FDA 2025-08-21 NDA219407 | 38.54 to 38.54 |
| R991 | IONS | layer_odds | Tryngolza (Autoinjector) Familial hyperchylomicronemia syndrome | 1.0 | approved: FDA 2024-12-19 NDA218614 | 38.54 to 38.54 |
| L1378 | BNTX | close_gate | 1378 Phase 2, A Phase II Clinical Trial Compa | missed |  | 103.45 to 103.45 |
| L1526 | ROG | close_unknown | 1526 Phase 3, Ocrevus | 2026-10-27 | CONSONANCE is a single-arm, open-label Phase IIIb study of Ocrevus in  |  |
| L1544 | ROG | close_gate | 1544 Phase 3, Piasky | met |  | 37.99 to 37.99 |

### New indication layers (seeds, additions and one override)

- INCY: tafasitamab first-line DLBCL, +1.15%
- AXSM: solriamfetol adult ADHD, +0.86%
- BMY: deucravacitinib SLE, +0.28% (with an override: NCT06875960 is a lupus continuation study BMS filed as Phase 4, which made SLE read as approved)
- ARGX: empasiprubart MMN, +0.11%
- BAYN: finerenone non-diabetic CKD, +0.09%
- GSK: Exdensur EGPA, +0.04%
- MRK: sac-TMT gastric, +0.02%
- LLY: orforglipron OSA, 0%: the pool sits inside the obesity label

No layer, with the reason recorded: Summit's China-only biliary study (no US filing), Sangamo AFFINE (rights returned), Sarepta SRP-9003 (single-arm), Sanofi lunsekimig asthma (Phase 2 only).

### Corrections found on the way

- BMS gate 1377 (POETYK SLE-2) stood met; it missed. Reopened and recorded missed, 2026-11-25.
- BMS gate 337 (Sjogren's) was closed met on the SLE release; it reads out in 2027. Reopened to pending.
- argenx gate 1320 and Biogen gate 1359 stood met and missed with no resolution of that outcome on the ledger; recorded with the first public date.
- Veppanu (vepdegestrant, NDA 219835) and Infilbray (NDA 221144) approvals confirmed at openFDA; the book's approvals table lacks both.

### Audit (one in five of the batch 2 writes, two layers)

All nine sampled writes correct. The Sunosi adult ADHD odds note claimed the 300 mg arm was significant (it was not) and the empasiprubart notes overstated the secondary endpoints and left out the lower MMN prevalence; the three texts are corrected (values unchanged). Noted, not changed: catalysts.resolved_event_date keeps old dates on 1201 and 1481 (no code reads it), and three closed gates keep an older unknown row beside the new met or missed one.

### Accounted

Every one of the 482 phase 1 items is in the live book as written (134), a recorded nil with its reason (330), closed as unknown (10) or a new layer (8); every one of the 210 leads gates is accounted (147 by phase 1, 54 by their own nil, 9 met or missed before). Unaccounted: 0 and 0 (phase1/account.py).

