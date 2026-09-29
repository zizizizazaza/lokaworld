// Arena (商学院) — palette. Newspaper style on the LokaWorld brand: bright
// warm paper, ink, one brand blue (focus and "sealed / verifiable"), green /
// red for up·hit·pass / down·miss·block·liquidation. Every colour carries a
// meaning; none is decoration.

export const BLUE = '#2547F4';
export const UP = '#157A41';
export const DOWN = '#B3402A';
export const INK = '#101116';

// Four bins, low → high (跌超 / 跌 / 涨 / 涨超): deep red → light red → light green → deep green.
export const BIN_COLOR = ['#B3402A', '#D08A72', '#7FA98C', '#157A41'];

// Organisation types: low-saturation tints, kept clear of the brand blue.
// Only used for the hatching inside an organisation's emblem.
export const TYPE_TINT = {
  trend: '#A8653A', arb: '#4E7C73', macro: '#7A6A92', event: '#8C5A6E', vc: '#9C8436',
  short: '#3E3E44', retail_hot: '#8A8A90', retail_contra: '#6E6E74', retail_dca: '#A3A3A8',
};
