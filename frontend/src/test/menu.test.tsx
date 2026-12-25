import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, expect, it, vi } from 'vitest';

import { App } from '../App';

beforeEach(() => {
  localStorage.setItem('tour-done', '1');
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ jobs: [] }), { status: 200 })));
});

it('the menu button opens and closes the menu, and says which it is', async () => {
  render(<MemoryRouter><App /></MemoryRouter>);
  const button = screen.getByRole('button', { name: 'Open menu' });
  const menu = document.getElementById(button.getAttribute('aria-controls')!)!;
  expect(menu).toContainElement(screen.getByRole('link', { name: 'Savings' }));
  expect(button).toHaveAttribute('aria-expanded', 'false');
  expect(menu).not.toHaveClass('is-open');

  await userEvent.click(button);
  expect(button).toHaveAttribute('aria-expanded', 'true');
  expect(button).toHaveAccessibleName('Close menu');
  expect(menu).toHaveClass('is-open');

  await userEvent.click(button);
  expect(button).toHaveAttribute('aria-expanded', 'false');
  expect(button).toHaveAccessibleName('Open menu');
  expect(menu).not.toHaveClass('is-open');
});

it('choosing a page closes the menu', async () => {
  render(<MemoryRouter><App /></MemoryRouter>);
  await userEvent.click(screen.getByRole('button', { name: 'Open menu' }));
  await userEvent.click(screen.getByRole('link', { name: 'Savings' }));
  expect(screen.getByRole('heading', { level: 1, name: 'Savings' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Open menu' })).toHaveAttribute('aria-expanded', 'false');
});
