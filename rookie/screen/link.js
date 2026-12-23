// Talks to server.py. A long job answers at once, and its end comes later as an event.
import {app, toast} from "./core.js";

export class Live {
  jobs = {};                                         // the long jobs, and what to do when they end

  now() { return Date.now(); }

  async state() { return (await fetch("state")).json(); }

  async post(path, body, type) {
    const ended = new Promise((resolve) => { this.jobs[path] = resolve; });
    let answer;
    try {
      const response = await fetch(path, {method: "POST", headers: {"Content-Type": type || "application/json"},
                                          body: type ? body : JSON.stringify(body || {})});
      answer = await response.json();
      if (answer.started) return await ended;
    } catch {
      answer = {error: "Rookie's program does not answer. Is it still running in the terminal?"};
    }
    delete this.jobs[path];
    if (answer.error) toast(answer.error);
    return answer;
  }

  jobEnded(path, answer) {
    if (answer.error) toast(answer.error);
    const next = this.jobs[path] || app.refresh;
    delete this.jobs[path];
    next(answer);
  }

  listen(heard) {
    const events = new EventSource("events");
    let connected = false;
    events.onopen = () => { if (connected) app.refresh(); connected = true; };      // the laptop slept
    events.onmessage = (message) => {
      const event = JSON.parse(message.data);
      if (event.kind === "done") this.jobEnded(event.path, event.answer); else heard(event);
    };
  }
}
