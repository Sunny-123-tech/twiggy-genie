"""Extract food preferences. No parser or language model can authorize checkout."""
import re
import os
import httpx
import json
from pydantic import ValidationError
from . import models as m

NUMBERS = dict(one=1,two=2,three=3,four=4,five=5,six=6,seven=7,eight=8,nine=9,ten=10,ek=1,do=2,teen=3,chaar=4)
EXCLUSIONS = {
    "peanut":r"peanuts?|groundnuts?|moongfali|mungfali",
    "tree_nut":r"tree[ _-]?nuts?|almonds?|cashews?|pistachios?",
    "soy":r"soy(?:a|beans?)?", "shellfish":r"shellfish|prawns?|shrimps?|crab",
    "egg":r"eggs?|anda", "gluten":r"gluten|wheat", "dairy":r"dairy|milk|doodh|lactose"
}
FOOD = ("hyderabadi chicken biryani","chicken biryani","paneer biryani","mutton biryani","egg biryani","veg dum biryani",
        "egg fried rice","veg fried rice","fried rice","paneer butter masala","butter chicken","paneer tikka","chilli paneer",
        "prawn curry","crab masala","fish fry","peanut chikki","gulab jamun","masala dosa","pani puri","vada pav","pav bhaji",
        "chole bhature","dal makhani","lemon rice","jeera rice","kadai paneer","chicken kathi roll","quinoa salad",
        "sprouts chaat","fruit custard","veg thali","biryani","dosa","idli","vada","paneer","chicken","prawn","crab",
        "fish","thali","rice","noodles","salad","khichdi","brownie","rasmalai","chaat","paratha","manchurian",
        "upma","dabeli","chikki","dal","roll","mutton","egg","rogan josh","sambar","custard")
CUISINES = {"chinese":"Chinese","south indian":"South Indian","north indian":"North Indian",
            "dessert":"Desserts","sweet":"Desserts","meetha":"Desserts","mithai":"Desserts",
            "street food":"Street Food","seafood":"Seafood","healthy":"Healthy"}
ALIASES = {"biryanis":"biryani","dosas":"dosa","prawns":"prawn","shrimps":"prawn","shrimp":"prawn",
           "sweets":"sweet","desserts":"dessert","veg biryani":"veg dum biryani","veggie":"veg","teekha":"spicy",
           "tikha":"spicy","teekhi":"spicy","kam spicy":"less spicy","not spicy":"mild","vegetarian":"veg",
           "non-veg":"nonveg","non veg":"nonveg","non vegetarian":"nonveg","aloo parathas":"aloo paratha"}

def normalize(text):
    t = re.sub(r"(?<=\d),(?=\d{3})","",text.lower().strip())
    t = re.sub(r"\s+"," ",t)
    for old,new in sorted(ALIASES.items(),key=lambda pair:-len(pair[0])):
        t = re.sub(r"\b"+old+r"\b",new,t)
    return t

def count(t):
    words = "|".join(NUMBERS)
    found = re.search(r"\b(?:for|make (?:that|it)|change (?:that|it) to|quantity|order|add|get me|set it to)\s+("+words+r"|\d+)\b(?!\s*(?:min|rupees?|rs\b|bucks|ke ))",t)
    if not found:
        found = re.search(r"\b("+words+r"|\d+)\s+(?:portions?|plates?|pieces?|servings?|veg|nonveg|spicy|jain|"+"|".join(FOOD)+r")\b",t)
    if not found and re.fullmatch(r"(?:"+words+r"|\d+)",t):
        found = re.match(r"(.*)",t)
    if not found:
        return None
    n = found.group(1)
    return int(n) if n.isdigit() else NUMBERS[n]

def parse(t):
    args = {}
    if re.search(r"\bjain\b",t): args["diet"]="jain"
    elif re.search(r"\beggetarian\b",t): args["diet"]="eggetarian"
    elif re.search(r"\bveg\b|no meat|meatless|shakahari",t): args["diet"]="veg"
    if re.search(r"\bnonveg\b",t) and "diet" not in args: args["veg_type"]="nonveg"
    exclude = set()
    clean = t
    for key,pattern in EXCLUSIONS.items():
        regex = r"\b(?:(?:no|without|avoid|exclude|allergic to|allergy to|bina|skip|free of|can't have)\s+(?:any )?(?:"+pattern+r")|(?:"+pattern+r")[ -](?:free|allergy|allergies|mat|nahi|nahi chahiye|ke bina))\b"
        if re.search(regex,t) or (re.search(r"\b(?:no|without|allergic to|avoid)\s+[^.;]{0,30}(?:,|and|or)\s*(?:"+pattern+r")\b",t)):
            exclude.add(key)
            clean = re.sub(regex,"",clean)
    if re.search(r"\b(?:no|without|allergic to|avoid) nuts?\b|\bnut[ -]free\b",t):
        exclude.update(["peanut","tree_nut"])
    if exclude:
        args["exclude_allergens"]=sorted(exclude)
    cap = re.search(r"(under|below|less than|within|up to|max(?:imum)?|at most|budget(?: of| is)?|no more than|upto)\s*(?:₹|inr|rs\.?)?\s*(\d+)\b(?!\s*(?:min|hours?))",t)
    rupees = re.search(r"(?:₹|inr|rs\.?)\s*(\d+)|(\d+)\s*(?:rupees?|rs\b|ke andar|ke neeche|se kam)",t)
    if cap:
        args["max_total"]=max(0,int(cap[2])-int(cap[1] in ["under","below","less than"]))
    elif rupees:
        args["max_total"]=max(0,int(rupees[1] or rupees[2])-int("se kam" in t or "ke neeche" in t))
    eta = re.search(r"(\d+)\s*(?:min(?:ute)?s?|mins?\b|minute mein|ghante|hours?)",t)
    if eta: args["max_eta_minutes"]=int(eta[1])*(60 if re.search("ghante|hour",eta[0]) else 1)
    if re.search(r"mild|less spicy|low spice|no spice|kam mirch",t): args["max_spice"]=2
    elif re.search(r"spicy|hot food|mirchi",t): args["min_spice"]=4
    if re.search(r"cheapest|cheap|sasta|budget friendly",t): args["sort_by"]="price"
    elif re.search(r"quick|fast|jaldi|soon|light",t): args["sort_by"]="eta"
    rating = re.search(r"(?:rated?|rating|stars?)\s*(?:above|at least|of)?\s*([0-5](?:\.\d)?)",t)
    if rating: args["min_rating"]=float(rating[1])
    for word,cuisine in CUISINES.items():
        if re.search(r"\b"+word+r"\b",clean):
            args["cuisine"]=cuisine
            break
    found = re.search(r"\b(r\d{3})\b",clean)
    if found: args["restaurant_id"]=found[1].upper()
    named = re.search(r"\bfrom ([a-z ]{2,40} \d{1,3})\b",clean)
    if named:
        args["query"]=named[1]
    else:
        key = next((k for k in FOOD if re.search(r"\b"+k+r"\b",clean)),None)
        if key: args["query"]=key
    return args

def constraints(args):
    return {k:v for k,v in args.items() if k in m.Rules.model_fields}

class Suggestion(m.Model):
    query: m.Short | None = None
    cuisine: m.Short | None = None

async def interpret(text):
    """Optional OpenAI-compatible function calling, scoped to catalogue keywords."""
    if not os.getenv("GENIE_MODEL") or not os.getenv("GENIE_API_KEY"):
        return {}
    function = dict(name="search_restaurants",description="Return only explicit dish or cuisine keywords. Leave empty if unsure.",parameters=Suggestion.model_json_schema())
    payload = dict(model=os.environ["GENIE_MODEL"],messages=[
        dict(role="system",content="Extract an Indian menu search in English. Never invent a dish or change constraints."),
        dict(role="user",content=text)],tools=[dict(type="function",function=function)],
        tool_choice=dict(type="function",function={"name":"search_restaurants"}))
    try:
        async with httpx.AsyncClient(timeout=6,trust_env=False) as client:
            res=await client.post(os.getenv("GENIE_BASE_URL","https://api.openai.com/v1").rstrip("/")+"/chat/completions",
                json=payload,headers={"Authorization":"Bearer "+os.environ["GENIE_API_KEY"]})
            res.raise_for_status()
            call=res.json()["choices"][0]["message"]["tool_calls"][0]["function"]
            if call["name"]=="search_restaurants":
                return Suggestion.model_validate_json(call["arguments"]).model_dump(exclude_none=True)
    except (httpx.HTTPError,ValueError,KeyError,IndexError,TypeError,ValidationError):
        pass
    return {}
