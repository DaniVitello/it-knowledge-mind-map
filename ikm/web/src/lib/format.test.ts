import { describe, expect, it } from 'vitest';
import { canonicalSectionKey, markLabel, relationTypeLabel, areaColor } from './format';

describe('canonicalSectionKey', () => {
  it('maps human headings to canonical keys', () => {
    expect(canonicalSectionKey('Estado actual')).toBe('estado_actual');
    expect(canonicalSectionKey('Errores comunes')).toBe('errores_comunes');
    expect(canonicalSectionKey('Ideas clave')).toBe('ideas_clave');
  });
  it('normalizes accents', () => {
    expect(canonicalSectionKey('Cómo funciona')).toBe('como_funciona');
    expect(canonicalSectionKey('Ejemplo mínimo')).toBe('ejemplo_minimo');
  });
  it('drops suffixes in parentheses', () => {
    expect(canonicalSectionKey('Detalles (avanzado)')).toBe('detalles');
  });
  it('unknown heading -> null', () => {
    expect(canonicalSectionKey('Sección inventada')).toBeNull();
    expect(canonicalSectionKey('')).toBeNull();
  });
});

describe('labels', () => {
  it('markLabel translates the integrity marks', () => {
    expect(markLabel('sin_verificar')).toBe('Sin verificar');
    expect(markLabel('verificar')).toBe('Verificar');
  });
  it('relationTypeLabel translates known types', () => {
    expect(relationTypeLabel('prerequisite')).toBe('Prerrequisito');
    expect(relationTypeLabel('untyped')).toBe('Relación');
  });
  it('the label is read from the concept being viewed', () => {
    expect(relationTypeLabel('prerequisite', 'out')).toBe('Es prerrequisito de');
    expect(relationTypeLabel('prerequisite', 'in')).toBe('Prerrequisito');
    expect(relationTypeLabel('uses', 'out')).toBe('Usa');
    expect(relationTypeLabel('uses', 'in')).toBe('Usado por');
    expect(relationTypeLabel('complements', 'in')).toBe('Complementa');
  });
  it('relationTypeLabel covers the whole contract enum', () => {
    expect(relationTypeLabel('depends_on')).toBe('Depende de');
    expect(relationTypeLabel('uses')).toBe('Usa');
    expect(relationTypeLabel('implements')).toBe('Implementa');
    expect(relationTypeLabel('communicates_with')).toBe('Se comunica con');
    expect(relationTypeLabel('complements')).toBe('Complementa');
    expect(relationTypeLabel('specializes')).toBe('Especializa');
    expect(relationTypeLabel('applied_in')).toBe('Se aplica en');
  });
  it('areaColor uses the area token with a fallback', () => {
    expect(areaColor('frontend')).toContain('--area-frontend');
    expect(areaColor(null)).toContain('148 163 184');
  });
});