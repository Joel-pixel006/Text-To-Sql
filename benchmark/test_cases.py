TEST_CASES = [
    {
        "id": "TC-01",
        "name": "Unique Customers vs. Orders (Sao Paulo)",
        "question": "How many customers do we have in Sao Paulo?",
        "user_reply": "Unique individual people for the entire state of Sao Paulo, counting delivered orders only.",
        "gold_sql": """
            SELECT COUNT(DISTINCT c.customer_unique_id)
            FROM customers c
            JOIN orders o ON c.customer_id = o.customer_id
            WHERE c.customer_state = 'SP'
              AND o.order_status = 'delivered';
        """,
    },
    {
        "id": "TC-02",
        "name": "Historical Date Trap (Last Month)",
        "question": "What were the worst 5 product categories last month?",
        "user_reply": "Use August 2018, measure total revenue including shipping for delivered orders purchased in that month.",
        "gold_sql": """
            SELECT COALESCE(ct.product_category_name_english, p.product_category_name) AS category,
                   ROUND(CAST(SUM(oi.price + oi.freight_value) AS DECIMAL(12, 2)), 2) AS total_revenue
            FROM order_items oi
            JOIN orders o ON oi.order_id = o.order_id
            JOIN products p ON oi.product_id = p.product_id
            LEFT JOIN category_translation ct ON p.product_category_name = ct.product_category_name
            WHERE o.order_status = 'delivered'
              AND o.order_purchase_timestamp >= '2018-08-01'
              AND o.order_purchase_timestamp < '2018-09-01'
            GROUP BY COALESCE(ct.product_category_name_english, p.product_category_name)
            ORDER BY total_revenue ASC
            LIMIT 5;
        """,
    },
    {
        "id": "TC-03",
        "name": "2017 Revenue & Order Status",
        "question": "What is our total revenue in 2017?",
        "user_reply": "Only delivered orders purchased in 2017, counting total paid including shipping.",
        "gold_sql": """
            SELECT ROUND(CAST(SUM(oi.price + oi.freight_value) AS DECIMAL(12, 2)), 2) AS total_revenue
            FROM order_items oi
            JOIN orders o ON oi.order_id = o.order_id
            WHERE o.order_status = 'delivered'
              AND o.order_purchase_timestamp >= '2017-01-01'
              AND o.order_purchase_timestamp < '2018-01-01';
        """,
    },
    {
        "id": "TC-04",
        "name": "City vs. State (Rio de Janeiro)",
        "question": "How many orders came from Rio de Janeiro?",
        "user_reply": "Total delivered orders from customers in the city of Rio de Janeiro.",
        "gold_sql": """
            SELECT COUNT(o.order_id)
            FROM orders o
            JOIN customers c ON o.customer_id = c.customer_id
            WHERE LOWER(c.customer_city) = 'rio de janeiro'
              AND o.order_status = 'delivered';
        """,
    },
    {
        "id": "TC-05",
        "name": "Top Categories Ranking & English Translation",
        "question": "Show our top 5 product categories.",
        "user_reply": "Rank by product price only (excluding shipping) for delivered orders, in English.",
        "gold_sql": """
            SELECT COALESCE(ct.product_category_name_english, p.product_category_name) AS category,
                   ROUND(CAST(SUM(oi.price) AS DECIMAL(12, 2)), 2) AS product_sales
            FROM order_items oi
            JOIN orders o ON oi.order_id = o.order_id
            JOIN products p ON oi.product_id = p.product_id
            LEFT JOIN category_translation ct ON p.product_category_name = ct.product_category_name
            WHERE o.order_status = 'delivered'
            GROUP BY COALESCE(ct.product_category_name_english, p.product_category_name)
            ORDER BY product_sales DESC
            LIMIT 5;
        """,
    },
    {
        "id": "TC-06",
        "name": "All Payment Methods Breakdown",
        "question": "How do customers pay for delivered orders?",
        "user_reply": "Show total delivered orders and total payment value for each payment method, sorted by highest payment value.",
        "gold_sql": """
            SELECT op.payment_type,
                   COUNT(DISTINCT o.order_id) AS delivered_orders,
                   ROUND(CAST(SUM(op.payment_value) AS DECIMAL(12, 2)), 2) AS total_paid
            FROM order_payments op
            JOIN orders o ON op.order_id = o.order_id
            WHERE o.order_status = 'delivered'
            GROUP BY op.payment_type
            ORDER BY total_paid DESC;
        """,
    },
    {
        "id": "TC-07",
        "name": "Direct Clear Prompt (Should Skip Clarification)",
        "question": "Show the top 5 Brazilian states by number of unique customers for delivered orders.",
        "user_reply": "Unique customers for delivered orders.",
        "gold_sql": """
            SELECT c.customer_state,
                   COUNT(DISTINCT c.customer_unique_id) AS unique_customers
            FROM customers c
            JOIN orders o ON c.customer_id = o.customer_id
            WHERE o.order_status = 'delivered'
            GROUP BY c.customer_state
            ORDER BY unique_customers DESC
            LIMIT 5;
        """,
    },
    {
        "id": "TC-08",
        "name": "Late Delivery Percentage",
        "question": "What percentage of delivered orders arrived late?",
        "user_reply": "Across all delivered orders, percentage delivered after the estimated delivery date, rounded to 2 decimal places.",
        "gold_sql": """
            SELECT ROUND(
                CAST(
                    100.0 * SUM(CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 1 ELSE 0 END)
                    / NULLIF(COUNT(*), 0)
                AS DECIMAL(10, 2)),
                2
            ) AS late_percentage
            FROM orders o
            WHERE o.order_status = 'delivered'
              AND o.order_delivered_customer_date IS NOT NULL;
        """,
    },
    {
        "id": "TC-09",
        "name": "Join Fan-Out Trap (Multi-Item Payment Inflation)",
        "question": "What is the total payment value for delivered orders containing health and beauty products?",
        "user_reply": "Count the full payment value once per delivered order that includes at least one 'health_beauty' item, without double-counting multi-item orders.",
        "gold_sql": """
            SELECT ROUND(CAST(SUM(op.payment_value) AS DECIMAL(12, 2)), 2) AS total_payment
            FROM order_payments op
            JOIN orders o ON op.order_id = o.order_id
            WHERE o.order_status = 'delivered'
              AND o.order_id IN (
                  SELECT DISTINCT oi.order_id
                  FROM order_items oi
                  JOIN products p ON oi.product_id = p.product_id
                  LEFT JOIN category_translation ct ON p.product_category_name = ct.product_category_name
                  WHERE COALESCE(ct.product_category_name_english, p.product_category_name) = 'health_beauty'
              );
        """,
    },
    {
        "id": "TC-10",
        "name": "Repeat Customer Retention Rate (CTE & Granularity)",
        "question": "What percentage of our customers are repeat buyers?",
        "user_reply": "Count unique individual people (not order IDs) who placed more than 1 delivered order, divided by all unique people with at least 1 delivered order, rounded to 2 decimal places.",
        "gold_sql": """
            WITH customer_orders AS (
                SELECT c.customer_unique_id,
                       COUNT(DISTINCT o.order_id) AS order_count
                FROM customers c
                JOIN orders o ON c.customer_id = o.customer_id
                WHERE o.order_status = 'delivered'
                GROUP BY c.customer_unique_id
            )
            SELECT ROUND(
                CAST(
                    100.0 * SUM(CASE WHEN order_count > 1 THEN 1 ELSE 0 END)
                    / NULLIF(COUNT(*), 0)
                AS DECIMAL(10, 2)),
                2
            ) AS repeat_rate
            FROM customer_orders;
        """,
    },
    {
        "id": "TC-11",
        "name": "Average Late Delivery Delay by Seller State",
        "question": "Which 5 seller states have the worst delivery delays?",
        "user_reply": "For delivered orders that arrived after their estimated delivery date, calculate the average delay in days (actual delivery minus estimated delivery) per distinct order-seller pair, top 5 states.",
        "gold_sql": """
            SELECT sub.seller_state,
                   ROUND(
                       CAST(
                           AVG(CAST(o.order_delivered_customer_date AS DATE) - CAST(o.order_estimated_delivery_date AS DATE))
                       AS DECIMAL(10, 2)),
                       2
                   ) AS avg_delay_days
            FROM (
                SELECT DISTINCT oi.order_id, s.seller_state
                FROM order_items oi
                JOIN sellers s ON oi.seller_id = s.seller_id
            ) sub
            JOIN orders o ON sub.order_id = o.order_id
            WHERE o.order_status = 'delivered'
              AND o.order_delivered_customer_date > o.order_estimated_delivery_date
            GROUP BY sub.seller_state
            ORDER BY avg_delay_days DESC
            LIMIT 5;
        """,
    },
    {
        "id": "TC-12",
        "name": "2018 Month-over-Month Revenue Growth (Window Function)",
        "question": "Show our month-over-month revenue growth percentage in 2018.",
        "user_reply": "For delivered orders purchased in 2018, calculate monthly gross revenue (product price + freight) and the percentage growth compared to the previous month, rounded to 2 decimal places, ordered chronologically.",
        "gold_sql": """
            WITH monthly_rev AS (
                SELECT SUBSTRING(CAST(o.order_purchase_timestamp AS VARCHAR), 1, 7) AS order_month,
                       SUM(oi.price + oi.freight_value) AS revenue
                FROM order_items oi
                JOIN orders o ON oi.order_id = o.order_id
                WHERE o.order_status = 'delivered'
                  AND o.order_purchase_timestamp >= '2018-01-01'
                  AND o.order_purchase_timestamp < '2019-01-01'
                GROUP BY SUBSTRING(CAST(o.order_purchase_timestamp AS VARCHAR), 1, 7)
            )
            SELECT order_month,
                   ROUND(CAST(revenue AS DECIMAL(12, 2)), 2) AS total_revenue,
                   ROUND(
                       CAST(
                           100.0 * (revenue - LAG(revenue) OVER (ORDER BY order_month))
                           / NULLIF(LAG(revenue) OVER (ORDER BY order_month), 0)
                       AS DECIMAL(10, 2)),
                       2
                   ) AS mom_growth_pct
            FROM monthly_rev
            ORDER BY order_month ASC;
        """,
    },
]