import { expect, test } from 'vitest';
import { createStandaloneHtml, LineageGraph, LineageGraphApp } from '../src/index';

test('exports the viewer and offline renderer', () => {
  for (const entry of [LineageGraph, LineageGraphApp, createStandaloneHtml]) {
    expect(entry).toBeTypeOf('function');
  }
});
