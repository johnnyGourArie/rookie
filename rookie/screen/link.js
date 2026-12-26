// Talks to server.py. A long job answers at once, and its end comes later as an event.
import {app, open, toast} from "./core.js";

// What went wrong. If there is nothing to think with yet, a small message is not enough.
function tell({error}) {
  if (error && app.state.lacks) open("lacks"); else if (error) toast(error);
}
const GONE = {error: "Rookie's program does not answer. Is it still running in the terminal?"};

export class Live {
  jobs = {};                                         // the long jobs, and what to do when they end
  sent = {};                                         // what is on its way

  now() { return Date.now(); }

  async state() { try { return await (await fetch("state")).json(); } catch { return GONE; } }

  // A second click on the same button waits for the first one.
  post(path, body, type) {
    const what = path + (type ? "" : JSON.stringify(body || {}));
    return this.sent[what] ||= this.send(path, body, type).finally(() => { delete this.sent[what]; });
  }

  async send(path, body, type) {
    const ended = new Promise((resolve) => { this.jobs[path] = resolve; });
    let answer;
    try {
      const response = await fetch(path, {method: "POST", headers: {"Content-Type": type || "application/json"},
                                          body: type ? body : JSON.stringify(body || {})});
      answer = await response.json();
      if (answer.started) return await ended;
    } catch { answer = GONE; }
    delete this.jobs[path];
    tell(answer);
    return answer;
  }

  jobEnded(path, answer) {
    tell(answer);
    const next = this.jobs[path] || app.refresh;
    delete this.jobs[path];
    next(answer);
  }

  // First come the events of what is still going on, then "connected". A lost connection comes back by itself.
  listen(heard) {
    return new Promise((ready) => {
      let run = null;
      new EventSource("events").onmessage = (message) => {
        const event = JSON.parse(message.data);
        if (event.kind !== "connected") heard(event);
        else if (run && run !== event.run) location.reload();      // the program was started again
        else { if (run) app.refresh(); run = event.run; ready(); }      // or the laptop slept
      };
      setTimeout(ready, 3000);
    });
  }
}
