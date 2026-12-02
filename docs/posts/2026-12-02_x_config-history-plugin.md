# Draft: X, config-history plugin and how to use it, Hebrew (2026-12-02)

Platform: X. Draft, single long post.
Source: CHANGELOG.md 0.3.0; README.md; HISTORY-FOLDER.md; docs/DECISIONS.md row 34 (setup comes first).
Variants: none. Assets: none.
Privacy gate: failed 2026-12-02: check 4. The plugin is not on origin/main yet (PR 8 is open, origin/main holds no .claude-plugin/ or skills/), and 0.3.0 is not tagged, so the install commands in the post do not work for a reader today. Setup coming first (decision row 34) is built and reviewed in the working tree but not committed, so the README at the linked repository still says there is no setup step. Checks 1, 2, 3, 5 and 6 pass: every claim was read against README.md and HISTORY-FOLDER.md in the working tree after the last fix round.

---

ההגדרות של Claude Code אצלי משתנות כל הזמן. לפעמים אני משנה אותן, לפעמים כלי אחר משנה אותן, ולפעמים זה סתם בטעות.
ו-Claude Code לא שומר שום היסטוריה של הקבצים האלה, אז כשמשהו נשבר אין לאן לחזור.
אז בניתי פלאגין, config-history, ששומר גרסאות של ה-config שלכם ב-~/.claude: settings.json, CLAUDE.md, skills, commands, agents ועוד.

התקנה מתוך Claude Code:
/plugin marketplace add razamit/config-history
/plugin install config-history@config-history

אחרי ההתקנה פותחים סשן חדש של Claude Code ומחכים כדקה, עד שהפלאגין מסיים להתקין את עצמו ברקע. ואז מריצים פעם אחת:
/config-history:setup
הוא שואל איפה לשמור את ההיסטוריה: בתיקייה של הפלאגין על המחשב, או בתיקייה שתבחרו, למשל תיקייה ב-Google Drive. עד שלא הרצתם את זה שום דבר לא נשמר, ומיד כשמסיימים הוא שומר את הגרסה הראשונה.
בתיקייה שבחרתם לכל מחשב יש תת-תיקייה משלו. הוא מציע הצפנה ואני ממליץ להפעיל אותה. המפתח הוא קובץ שנשאר על המחשב, ושומרים עותק שלו במנהל סיסמאות.

מאותו רגע, בתחילת כל סשן ובסופו הוא שומר גרסה חדשה, רק אם משהו השתנה. צריך Python 3.9 ומעלה, שכבר מגיע עם macOS.

לחזור לגרסה קודמת:
/config-history:restore
הוא מציג את הגרסאות, מראה מה ישתנה, ומשחזר רק אחרי שאתם מאשרים. אחר כך מפעילים מחדש את Claude Code.
טעיתם? זה מבטל את השחזור האחרון:
/config-history:undo
אפשר גם פשוט לשאול את קלוד מה השתנה בהגדרות מאתמול.

במחשב חדש מתקינים את הפלאגין, מוודאים שהתיקייה מסונכרנת, מכינים את העותק של קובץ המפתח, ומריצים:
/config-history:setup new computer

פרטי ההתחברות לא נשמרים אף פעם. בינתיים נבדק רק על macOS.

https://github.com/razamit/config-history

---
