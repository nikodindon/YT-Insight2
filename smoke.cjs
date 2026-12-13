const { chromium } = require("playwright");
(async () => {
  const b = await chromium.launch({
    executablePath: process.env.CHROMIUM || "/usr/bin/chromium",
    args: ["--no-sandbox"],
  });
  try {
    const p = await b.newPage({ viewport: { width: 1380, height: 940 } });
    let created;
    p.on("response", async (r) => {
      if (r.status() === 202) created = (await r.json()).id;
    });
    p.setDefaultTimeout(5000);
    p.on("pageerror", console.log);
    p.on("console", (m) => console.log(m.text().slice(0, 120)));
    await p.goto("http://127.0.0.1:8765");
    await p.waitForSelector("#sections input", { state: "attached" });
    await p.screenshot({ path: "/tmp/studio.png", fullPage: true });
    await p.click("#sample");
    await p.click("#submit");
    await p.waitForSelector("#content div");
    await p.fill("#filter", "musée");
    if ((await p.locator("#content div").count()) !== 1)
      throw Error("Recherche");
    for (const id of ["md", "json"]) {
      const [dl] = await Promise.all([
        p.waitForEvent("download"),
        p.click("#" + id),
      ]);
      console.log(dl.suggestedFilename());
    }
    await p.click("#again");
    await p.click("#theme");
    await p.setViewportSize({ width: 375, height: 820 });
    if (await p.evaluate(() => document.documentElement.scrollWidth > 375))
      throw Error("Mobile");
    await p.click("nav button");
    if (!created || (await p.evaluate(() => active)) !== created)
      throw Error("Dossier inattendu");
    p.on("dialog", (d) => d.accept());
    await p.click("#delete");
    await p.waitForSelector("#editor");
    console.log("OK");
  } finally {
    await b.close();
  }
})();
