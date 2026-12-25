import { describe, expect, it } from 'vitest';
import { canonicalSectionKey, markLabel, relationTypeLabel, areaColor } from './format';

describe('canonicalSectionKey', () => {
  it('mapea headings humanos a claves canónicas', () => {
    expect(canonicalSectionKey('Estado actual')).toBe('estado_actual');
    expect(canonicalSectionKey('Errores comunes')).toBe('errores_comunes');
    expect(canonicalSectionKey('Ideas clave')).toBe('ideas_clave');
  });
  it('normaliza tildes', () => {
    expect(canonicalSectionKey('Cómo funciona')).toBe('como_funciona');
    expect(canonicalSectionKey('Ejemplo mínimo')).toBe('ejemplo_minimo');
  });
  it('descarta sufijos entre paréntesis', () => {
    expect(canonicalSectionKey('Detalles (avanzado)')).toBe('detalles');
  });
  it('heading desconocido -> null', () => {
    expect(canonicalSectionKey('Sección inventada')).toBeNull();
    expect(canonicalSectionKey('')).toBeNull();
  });
});

describe('etiquetas', () => {
  it('markLabel traduce las marcas de integridad', () => {
    expect(markLabel('sin_verificar')).toBe('Sin verificar');
    expect(markLabel('verificar')).toBe('Verificar');
  });
  it('relationTypeLabel traduce tipos conocidos', () => {
    expect(relationTypeLabel('prerequisite')).toBe('Prerrequisito');
    expect(relationTypeLabel('untyped')).toBe('Relación');
  });
  it('la etiqueta se lee desde el concepto que se mira', () => {
    expect(relationTypeLabel('prerequisite', 'out')).toBe('Es prerrequisito de');
    expect(relationTypeLabel('prerequisite', 'in')).toBe('Prerrequisito');
    expect(relationTypeLabel('uses', 'out')).toBe('Usa');
    expect(relationTypeLabel('uses', 'in')).toBe('Usado por');
    expect(relationTypeLabel('complements', 'in')).toBe('Complementa');
  });
  it('relationTypeLabel cubre todo el enum del contrato', () => {
    expect(relationTypeLabel('depends_on')).toBe('Depende de');
    expect(relationTypeLabel('uses')).toBe('Usa');
    expect(relationTypeLabel('implements')).toBe('Implementa');
    expect(relationTypeLabel('communicates_with')).toBe('Se comunica con');
    expect(relationTypeLabel('complements')).toBe('Complementa');
    expect(relationTypeLabel('specializes')).toBe('Especializa');
    expect(relationTypeLabel('applied_in')).toBe('Se aplica en');
  });
  it('areaColor usa el token del área con fallback', () => {
    expect(areaColor('frontend')).toContain('--area-frontend');
    expect(areaColor(null)).toContain('148 163 184');
  });
});