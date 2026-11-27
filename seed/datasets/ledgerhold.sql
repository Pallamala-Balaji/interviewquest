CREATE TABLE scrolls (id INTEGER PRIMARY KEY, title TEXT, author TEXT, shelf INTEGER, damaged INTEGER);
INSERT INTO scrolls VALUES
  (1, 'Harvest Accounts', 'Old Tomas', 1, 0),
  (2, 'Songs of the Gate', 'Mira', 1, 1),
  (3, 'Map of the Canals', 'Finn', 2, 0),
  (4, 'Lamplighter Rules', 'Wren', 2, 1),
  (5, 'Book of Weights', 'Old Tomas', 3, 0),
  (6, 'Tax of Salt', 'Hale', 3, 1),
  (7, 'Guild Charters', 'Mira', 4, 0),
  (8, 'Ink Recipes', 'Finn', 4, 1),
  (9, 'River Floods', 'Wren', 5, 0),
  (10, 'Lost Verses', 'Hale', 5, 1);

CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT, guild TEXT, age INTEGER, district TEXT, last_seen TEXT);
INSERT INTO people VALUES
  (1, 'Mira', 'Clerks', 24, 'archive', 'Records Hall'),
  (2, 'Old Tomas', 'Gatekeepers', 71, 'gate', 'North Gate'),
  (3, 'Finn', 'Bakers', 33, 'market', 'Salt Market'),
  (4, 'Wren', 'Lamplighters', 29, 'canals', 'Canal Bridge'),
  (5, 'Hale', 'Clerks', 52, 'archive', 'Records Hall'),
  (6, 'Bram', 'Painters', 45, 'harbour', 'Old Harbour'),
  (7, 'Skye', 'Couriers', 27, 'market', 'Salt Market'),
  (8, 'Pip', 'Lamplighters', 61, 'tower', 'Clock Tower'),
  (9, 'Echo', 'Bakers', 38, 'canals', 'Canal Bridge'),
  (10, 'Vale', 'Gatekeepers', 58, 'gate', 'North Gate');

CREATE TABLE payments (id INTEGER PRIMARY KEY, who TEXT, coins INTEGER, district TEXT);
INSERT INTO payments VALUES
  (1, 'Tomas', 620, 'market'),
  (2, 'Finn', 540, 'market'),
  (3, 'Bram', 950, 'harbour'),
  (4, 'Skye', 480, 'market'),
  (5, 'Hale', 300, 'archive'),
  (6, 'Vale', 700, 'gate'),
  (7, 'Wren', 505, 'market'),
  (8, 'Pip', 90, 'tower'),
  (9, 'Mira', 60, 'archive'),
  (10, 'Echo', 820, 'gate');