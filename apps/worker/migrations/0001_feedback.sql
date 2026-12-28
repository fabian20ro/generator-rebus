CREATE TABLE feedback (
  puzzleId TEXT NOT NULL, revision TEXT NOT NULL, clueId TEXT NOT NULL,
  votes INTEGER NOT NULL,
  easy INTEGER NOT NULL, medium INTEGER NOT NULL, hard INTEGER NOT NULL,
  unclear INTEGER NOT NULL, incorrect INTEGER NOT NULL, typo INTEGER NOT NULL,
  observed INTEGER NOT NULL, withReveal INTEGER NOT NULL,
  PRIMARY KEY (puzzleId, revision, clueId)
) WITHOUT ROWID;

CREATE VIEW feedback_report AS
SELECT *,
  1.0 * hard / NULLIF(easy + medium + hard, 0) AS hardRate,
  1.0 * withReveal / NULLIF(observed, 0) AS revealRate
FROM feedback;
