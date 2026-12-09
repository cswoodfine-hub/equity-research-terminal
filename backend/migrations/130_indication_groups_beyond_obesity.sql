-- Disease groups beyond obesity (step 8 of docs/plans/2026-12-08-news-to-valuation.md).
--
-- Migration 065 grouped the names one population is written under, and seeded obesity
-- only. These are the next groups, each found the same way and each justified by the
-- book's own rows rather than by a disease ontology: two claimants on different
-- indication names wrote the same pool (prevalence times eligible share, to the cent),
-- and the seed text of at least one says it copied the other's population. Read on
-- 2026-12-09 from every modelled claimant's pool; candidates the names or MeSH suggested
-- whose pools differ were left out (Eczema is atopic dermatitis under twelve, not the
-- adult pool the six atopic dermatitis claimants share; the multiple sclerosis subtypes,
-- the myositis subtypes and the urticaria subtypes each carry a population of their own).
--
-- A group only says which names may share. pool_crowding still pools only claimants
-- whose population is the same figure, so a name in a group whose rows carry a
-- different population is solved alone, as before.

INSERT OR IGNORE INTO indication_groups (indication_name, group_key, note) VALUES
 ('Carcinoma, Non-Small-Cell Lung', 'nsclc', 'the lung cancer pool (data/epidemiology.csv, 192,650 a year) every line of non-small-cell lung cancer is written against'),
 ('Lung Neoplasms', 'nsclc', 'ivonescimab''s HARMONi-10 row: eligible share 0.0532 of the same 192,650, reused by name from azn_oleclumab.csv as the identical setting (unresectable stage III after chemoradiation), so the two claim the same 10,249 patients a year'),
 ('Adenocarcinoma of Lung', 'nsclc', 'ivonescimab''s HARMONi row: the post-TKI EGFR-mutant funnel reused by name from the sacituzumab tirumotecan, telisotuzumab adizutecan and iza-bren seeds, 9,787 patients a year, the figure those three carry on non-small-cell lung cancer. As written it is 107,168 x 0.09132 = 9,786.58 against their 192,650 x 0.0508 = 9,786.62, so the solve, which pools a figure only where it agrees to the cent, keeps it alone until the seed writes the same pool'),
 ('Cardiovascular Diseases', 'lipoprotein_a', 'olpasiran''s population: adults with lipoprotein(a) above 50 mg/dL with established disease, 53,395,654 times 0.09'),
 ('Hyperlipoproteinemias', 'lipoprotein_a', 'MK-7262 and DII235 carry the olpasiran row''s pool, copied verbatim, the same 4,805,609 adults'),
 ('Diabetic Neuropathies', 'painful_diabetic_neuropathy', 'suzetrigine and VX-993: US adults with painful diabetic peripheral neuropathy recognised in claims in a year, 1,822,186, the pool the book already holds on LY4065967'),
 ('Chronic Pain', 'painful_diabetic_neuropathy', 'LY4065967 sits here and carries the same 1,822,186 adults with painful diabetic peripheral neuropathy (Bromberg et al., Endocrine 2024)'),
 ('Amyloidosis', 'attr_amyloidosis', 'nucresiran''s polyneuropathy line on the broad descriptor: 8,469 US patients (Laires et al.)'),
 ('Amyloid Neuropathies, Familial', 'attr_amyloidosis', 'nex-z''s polyneuropathy row, the 8,469 the book holds for nucresiran''s polyneuropathy line'),
 ('Amyloidosis, Hereditary, Transthyretin-Related', 'attr_amyloidosis', 'nex-z''s cardiomyopathy row (65,743, Laires et al.); the same disease, so a second cardiomyopathy claimant on this figure would share it'),
 ('Alzheimer Disease', 'alzheimers', 'the Alzheimer''s Association population, 7.4mm, every Alzheimer line is written against'),
 ('Preclinical Alzheimer''s disease', 'alzheimers', 'donanemab''s TRAILBLAZER-ALZ 3 row carries 7.4mm times 2.1324, the same pool remternetug''s preclinical row carries on Alzheimer Disease');
