// Lịch sử hoàn tác / làm lại tối đa `maxSteps` bước bằng bản sao sâu độc lập.

const clone = (value) => structuredClone(value);

export class History {
  constructor(maxSteps = 50) {
    if (!Number.isInteger(maxSteps) || maxSteps < 1) {
      throw new Error('maxSteps phải là số nguyên dương');
    }
    this.maxSteps = maxSteps;
    this.past = [];
    this.present = null;
    this.future = [];
  }

  reset(initialState) {
    this.past = [];
    this.present = initialState === undefined ? null : clone(initialState);
    this.future = [];
  }

  push(nextState) {
    const snap = clone(nextState);
    if (this.present !== null) {
      if (JSON.stringify(this.present) === JSON.stringify(snap)) return false;
      this.past.push(this.present);
      if (this.past.length > this.maxSteps) {
        this.past.shift();
      }
    }
    this.present = snap;
    this.future = [];
    return true;
  }

  undo() {
    if (!this.canUndo) return null;
    this.future.push(this.present);
    this.present = this.past.pop();
    return clone(this.present);
  }

  redo() {
    if (!this.canRedo) return null;
    this.past.push(this.present);
    if (this.past.length > this.maxSteps) {
      this.past.shift();
    }
    this.present = this.future.pop();
    return clone(this.present);
  }

  get canUndo() {
    return this.past.length > 0;
  }

  get canRedo() {
    return this.future.length > 0;
  }

  get undoCount() {
    return this.past.length;
  }

  get redoCount() {
    return this.future.length;
  }
}
