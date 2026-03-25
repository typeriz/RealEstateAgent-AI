'use client';

import React, { InputHTMLAttributes, forwardRef } from 'react';

export interface SearchInputProps extends InputHTMLAttributes<HTMLInputElement> {}

const SearchInput = forwardRef<HTMLInputElement, SearchInputProps>(({ style, ...props }, ref) => (
  <input
    ref={ref}
    type="search"
    {...props}
    style={{
      width: '100%',
      minHeight: 44,
      borderRadius: 'var(--radius-xl)',
      border: '1px solid var(--border)',
      background: 'var(--surface)',
      color: 'var(--text-primary)',
      padding: '0 14px',
      outline: 'none',
      ...style,
    }}
  />
));

SearchInput.displayName = 'SearchInput';

export default SearchInput;
