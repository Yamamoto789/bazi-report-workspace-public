"use strict";
// All requests are for fixed same-origin assets. Inputs stay in worker memory.
self.onmessage = async ({data}) => {
  try {
    const indexURL = new URL("./runtime/", self.location.href).href;
    importScripts(indexURL + "pyodide.js");
    const [py, response] = await Promise.all([loadPyodide({indexURL}), fetch(indexURL + "engine.zip")]);
    if (!response.ok) throw Error();
    py.unpackArchive(await response.arrayBuffer(), "zip");
    self.postMessage({busy:true});
    const cast = py.runPython("import zoneinfo, os\nzoneinfo.reset_tzpath([os.path.abspath('tzdata/zoneinfo')])\nfrom web_chart import cast\ncast");
    self.postMessage(JSON.parse(cast(JSON.stringify(data))));
  } catch {
    self.postMessage({error:"runtime"});
  }
};
