import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import ReopenHistory from './ReopenHistory';

describe('ReopenHistory', () => {
    it('renders nothing without history', () => {
        const { container } = render(<ReopenHistory history={[]} />);

        expect(container).toBeEmptyDOMElement();
    });

    it('lists each reopen with user, previous close date and reason', () => {
        render(
            <ReopenHistory
                history={[
                    { reopened_at: '2026-12-19T08:30:00', user: 'admin', reason: '客戶再發', previous_close_date: '2026-12-01' },
                    { reopened_at: null, user: null, reason: '補資料', previous_close_date: null },
                ]}
            />,
        );

        expect(screen.getByText(/曾重新開啟 2 次/)).toBeInTheDocument();
        expect(screen.getByText(/（admin），原結案日 2026-12-01/)).toBeInTheDocument();
        expect(screen.getByText('客戶再發')).toBeInTheDocument();
        expect(screen.getByText('補資料')).toBeInTheDocument();
    });
});
