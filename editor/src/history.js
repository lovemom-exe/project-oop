function copyState(state) {
  return structuredClone(state);
}

export class History {
  constructor(initialState = [], limit = 50) {
    this.limit = Math.max(1, limit);
    this.states = [copyState(initialState)];
    this.index = 0;
  }

  record(state) {
    const next = copyState(state);
    if (JSON.stringify(this.states[this.index]) === JSON.stringify(next)) return;
    this.states = this.states.slice(0, this.index + 1);
    this.states.push(next);
    if (this.states.length > this.limit + 1) this.states.shift();
    this.index = this.states.length - 1;
  }

  undo() {
    if (!this.canUndo) return null;
    this.index -= 1;
    return copyState(this.states[this.index]);
  }

  redo() {
    if (!this.canRedo) return null;
    this.index += 1;
    return copyState(this.states[this.index]);
  }

  get canUndo() {
    return this.index > 0;
  }

  get canRedo() {
    return this.index < this.states.length - 1;
  }
}
