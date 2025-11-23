from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import json
from datetime import datetime

from portfolio.aggregator import process_portfolio_data
from portfolio.optimizer import optimize_family_portfolio, generate_efficient_frontier
from portfolio.risk_analyzer import (
    analyze_portfolio_risk,
    simulate_scenarios,
    get_default_scenarios,
    apply_scenario_to_all
)
from database.data_loader import (
    get_current_price,
    get_historical_data,
    check_symbols_validity
)
from utils.validators import validate_portfolio_json
from visualizations.charts import (
    create_family_treemap,
    create_member_comparison_bar,
    create_risk_indicator
)

app = FastAPI(
    title="Portfolio Analytics API",
    description="FastAPI backend for family portfolio analytics",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

HARDCODED_JSON = {
    "email": "diversified.family@example.com",
    "investor": [
        {
            "id": "INV001",
            "name": "Arjun Kumar",
            "stocks": [
                {"symbol": "RELIANCE", "quantity": "20", "cost_basis": "2400.00"},
                {"symbol": "HDFCBANK", "quantity": "30", "cost_basis": "1600.00"},
                {"symbol": "ITC", "quantity": "100", "cost_basis": "420.00"},
                {"symbol": "SUNPHARMA", "quantity": "40", "cost_basis": "1520.00"},
                {"symbol": "MARUTI", "quantity": "5", "cost_basis": "11800.00"}
            ]
        },
        {
            "id": "INV002",
            "name": "Kavita Kumar",
            "stocks": [
                {"symbol": "TCS", "quantity": "25", "cost_basis": "3100.00"},
                {"symbol": "WIPRO", "quantity": "80", "cost_basis": "410.00"},
                {"symbol": "AXISBANK", "quantity": "50", "cost_basis": "1050.00"},
                {"symbol": "LT", "quantity": "15", "cost_basis": "3300.00"},
                {"symbol": "BHARTIARTL", "quantity": "60", "cost_basis": "780.00"}
            ]
        },
        {
            "id": "INV003",
            "name": "Rohan Kumar",
            "stocks": [
                {"symbol": "ICICIBANK", "quantity": "70", "cost_basis": "950.00"},
                {"symbol": "TATAMOTORS", "quantity": "100", "cost_basis": "850.00"},
                {"symbol": "HINDUNILVR", "quantity": "20", "cost_basis": "2300.00"},
                {"symbol": "SBIN", "quantity": "120", "cost_basis": "580.00"}
            ]
        }
    ]
}


class StockData(BaseModel):
    symbol: str
    quantity: str
    cost_basis: str


class InvestorData(BaseModel):
    id: str
    name: str
    stocks: List[StockData]


class PortfolioRequest(BaseModel):
    email: str
    investor: List[InvestorData]


class OptimizationRequest(BaseModel):
    portfolio_data: Dict[str, Any]
    method: str = "max_sharpe"
    target_return: Optional[float] = None


class RiskAnalysisRequest(BaseModel):
    portfolio_data: Dict[str, Any]
    confidence_level: float = 0.95


class ScenarioRequest(BaseModel):
    portfolio_data: Dict[str, Any]
    scenario_name: str = "Market Crash (-20%)"
    custom_changes: Optional[Dict[str, float]] = None


class ValidateSymbolsRequest(BaseModel):
    symbols: List[str]


class ChartRequest(BaseModel):
    portfolio_data: Dict[str, Any]
    view: str = "family"


@app.get("/api/market/price/{symbol}")
def get_stock_price(symbol: str):
    try:
        price = get_current_price(symbol)
        if price is None:
            raise HTTPException(status_code=404, detail=f"Price not found for symbol: {symbol}")

        return {
            "success": True,
            "data": {
                "symbol": symbol,
                "price": price,
                "timestamp": datetime.now().isoformat()
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/market/historical/{symbol}")
def get_stock_historical(symbol: str, days: int = 252):
    try:
        hist_df = get_historical_data([symbol], days=days)

        if hist_df.empty:
            raise HTTPException(status_code=404, detail=f"No historical data for symbol: {symbol}")

        symbol_data = hist_df[hist_df['symbol'] == symbol]

        return {
            "success": True,
            "data": {
                "symbol": symbol,
                "dates": symbol_data['date'].dt.strftime('%Y-%m-%d').tolist(),
                "closes": symbol_data['close'].tolist()
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/market/validate-symbols")
def validate_symbols(request: ValidateSymbolsRequest):
    try:
        valid_symbols, invalid_symbols = check_symbols_validity(request.symbols)

        return {
            "success": True,
            "data": {
                "valid": valid_symbols,
                "invalid": invalid_symbols
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/portfolio/analyze")
def analyze_portfolio(portfolio: PortfolioRequest):
    try:
        portfolio_dict = portfolio.model_dump()
        result = process_portfolio_data(portfolio_dict)

        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/portfolio/demo")
def get_demo_portfolio():
    try:
        result = process_portfolio_data(HARDCODED_JSON)

        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/portfolio/validate")
def validate_portfolio(portfolio: PortfolioRequest):
    try:
        portfolio_dict = portfolio.model_dump()
        is_valid, error_message = validate_portfolio_json(portfolio_dict)

        return {
            "valid": is_valid,
            "errors": [] if is_valid else [error_message]
        }
    except Exception as e:
        return {
            "valid": False,
            "errors": [str(e)]
        }


@app.post("/api/risk/analyze")
def analyze_risk(request: RiskAnalysisRequest):
    try:
        risk_data = analyze_portfolio_risk(
            request.portfolio_data,
            confidence_level=request.confidence_level
        )

        response_data = {
            "concentration_risk": risk_data['concentration_risk'],
            "var": risk_data['var'],
            "cvar": risk_data['cvar'],
            "risk_contributions": risk_data['risk_contributions']
        }

        if not risk_data['correlation_matrix'].empty:
            response_data["correlation_matrix"] = risk_data['correlation_matrix'].to_dict()

        return {
            "success": True,
            "data": response_data
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/risk/scenario")
def run_scenario(request: ScenarioRequest):
    try:
        portfolio_data = request.portfolio_data
        all_symbols = list(portfolio_data['family_holdings'].keys())

        if request.custom_changes:
            scenario = {
                'name': 'Custom Scenario',
                'stock_changes': request.custom_changes
            }
        else:
            scenarios = get_default_scenarios()
            scenario = next(
                (s for s in scenarios if s['name'] == request.scenario_name),
                scenarios[0]
            )

            scenario_map = {
                "Market Crash (-20%)": -20,
                "Market Rally (+15%)": 15
            }
            default_change = scenario_map.get(request.scenario_name, 0)
            scenario = apply_scenario_to_all(scenario, all_symbols, default_change)

        results = simulate_scenarios(portfolio_data, [scenario])

        if not results:
            raise HTTPException(status_code=500, detail="Scenario simulation failed")

        return {
            "success": True,
            "data": results[0]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/risk/scenarios/default")
def get_default_scenario_list():
    try:
        scenarios = get_default_scenarios()

        scenario_list = []
        for scenario in scenarios:
            scenario_list.append({
                "name": scenario['name'],
                "description": f"Scenario: {scenario['name']}",
                "stock_changes": scenario['stock_changes']
            })

        return {
            "success": True,
            "data": scenario_list
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/charts/treemap")
def get_treemap_data(request: ChartRequest):
    try:
        portfolio_data = request.portfolio_data

        if request.view == "family":
            fig = create_family_treemap(portfolio_data)
        else:
            member_name = request.view
            member_data = next(
                (m for m in portfolio_data['members'] if m['name'] == member_name),
                None
            )
            if not member_data:
                raise HTTPException(status_code=404, detail=f"Member not found: {member_name}")

            from visualizations.charts import create_member_treemap
            fig = create_member_treemap(member_data)

        fig_json = json.loads(fig.to_json())

        return {
            "success": True,
            "data": fig_json
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/charts/member-comparison")
def get_member_comparison(request: ChartRequest):
    try:
        portfolio_data = request.portfolio_data
        fig = create_member_comparison_bar(portfolio_data['members'])

        fig_json = json.loads(fig.to_json())

        return {
            "success": True,
            "data": fig_json
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/charts/risk-gauge")
def get_risk_gauge(request: ChartRequest):
    try:
        portfolio_data = request.portfolio_data
        risk_score = portfolio_data['family']['risk_score']

        fig = create_risk_indicator(risk_score)
        fig_json = json.loads(fig.to_json())

        return {
            "success": True,
            "data": fig_json
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)