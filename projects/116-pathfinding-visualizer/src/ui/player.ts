/**
 * The playhead over a recorded search. It holds no timers: the caller reports
 * elapsed time, which keeps it independent of the screen's refresh rate and
 * trivial to test.
 */
export class Player {
  /** Steps per second. */
  speed = 60;
  private lengthValue = 0;
  private positionValue = 0;
  private playingValue = false;
  /** Fraction of a step carried over between frames. */
  private remainder = 0;

  get length(): number {
    return this.lengthValue;
  }
  get position(): number {
    return this.positionValue;
  }
  get playing(): boolean {
    return this.playingValue;
  }
  get atEnd(): boolean {
    return this.positionValue === this.lengthValue;
  }

  /** Switches to a new recording, paused at its beginning or its end. */
  load(length: number, where: 'start' | 'end'): void {
    this.lengthValue = length;
    this.seek(where === 'end' ? length : 0);
  }

  /** Plays on, or from the beginning if already finished. */
  play(): void {
    if (this.atEnd) this.positionValue = 0;
    this.remainder = 0;
    this.playingValue = true;
  }

  pause(): void {
    this.playingValue = false;
  }

  /** Jumps to a step (clamped to the recording) and pauses. */
  seek(position: number): void {
    this.positionValue = Math.min(Math.max(Math.round(position), 0), this.lengthValue);
    this.pause();
  }

  /** Advances by elapsed time. Returns whether the position changed. */
  tick(elapsedMs: number): boolean {
    if (!this.playingValue) return false;
    this.remainder += (elapsedMs / 1000) * this.speed;
    const steps = Math.floor(this.remainder);
    this.remainder -= steps;
    this.positionValue = Math.min(this.positionValue + steps, this.lengthValue);
    if (this.atEnd) this.pause();
    return steps > 0;
  }
}
