// The page configuration. Everything an operator may need to change is here.

/** Database to load, relative to the page. Gzipped; see web/README.md. */
export const DB_URL = "db/battle_spirits.db.gz";
/** Size shown on the progress bar when the server sends no Content-Length. */
export const DB_SIZE_HINT = 12_000_000;
/**
 * The page refuses any schema_version outside this minor series (ADR 0013,
 * decision 7): "1.1" accepts 1.1.0, 1.1.1, ... and refuses 1.0.x and 1.2.x.
 */
export const EXPECTED_SCHEMA = "1.1";
/**
 * Image kill switch (ADR 0013, decision 6). false: no image is ever requested
 * from batspi.com and the thumbnail opt-in is ignored.
 */
export const IMAGES_ENABLED = true;

export const GITHUB_REPO = "https://github.com/AleFire99/BS_Database";
export const ISSUES_URL = `${GITHUB_REPO}/issues`;

/** docs/sources/policy.md section 4, verbatim. */
export const ATTRIBUTION = `Card data compiled from batspi.com (https://batspi.com/), a Japanese Battle Spirits fan wiki.
Battle Spirits and all card names, texts and artwork are © BANDAI / SUNRISE and their respective rights holders.
This is an unofficial fan project, not affiliated with or endorsed by BANDAI.
English text is machine-translated unless marked otherwise.`;
