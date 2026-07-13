document.addEventListener('DOMContentLoaded', () => {
    // 1. Prevent selecting a due date in the past on the create-task form
    const dueDateInput = document.getElementById('due_date');
    if (dueDateInput) {
        const today = new Date();
        const yyyy = today.getFullYear();
        let mm = today.getMonth() + 1; // Months start at 0
        let dd = today.getDate();

        if (mm < 10) {
            mm = '0' + mm;
        }
        if (dd < 10) {
            dd = '0' + dd;
        }

        const formattedToday = `${yyyy}-${mm}-${dd}`;
        dueDateInput.setAttribute('min', formattedToday);
    }

    // 2. Apply priority color borders to task cards dynamically
    const taskCards = document.querySelectorAll('.list-item-card, .task-detail-card');
    taskCards.forEach(card => {
        const priorityBadge = card.querySelector('[data-priority]');
        if (priorityBadge) {
            const priority = priorityBadge.getAttribute('data-priority').trim().toLowerCase();
            // Remove any existing priority classes
            card.classList.remove('priority-border-low', 'priority-border-medium', 'priority-border-high');
            // Add the new class
            card.classList.add(`priority-border-${priority}`);
        }
    });
});
