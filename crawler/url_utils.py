import urllib.parse

ALLOWED_HOSTS = {"www.learncpp.com", "learncpp.com"}

def normalize_url(url: str) -> str:
    """
    Canonicalizes a LearnCpp URL by:
    1. Lowercasing the scheme and netloc.
    2. Stripping URL fragments (e.g., #section).
    3. Stripping query parameters (preventing ?replyTo=1 duplicate tracking).
    4. Removing trailing slashes for standard canonical comparison.
    """
    if not url:
        return ""
        
    parsed = urllib.parse.urlparse(url)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path
    
    # Remove trailing slash to establish a strict canonical baseline
    if path.endswith('/') and len(path) > 1:
        path = path[:-1]
        
    return urllib.parse.urlunparse((scheme, netloc, path, '', '', ''))

def is_valid_host(url: str) -> bool:
    """Explicitly allows only the exact intended hosts, preventing substring spoofing."""
    if not url:
        return False
    parsed = urllib.parse.urlparse(url)
    return parsed.netloc.lower() in ALLOWED_HOSTS

def is_valid_tutorial_link(url: str) -> bool:
    """Check if the URL strictly belongs to the instructional structure."""
    if not url or not is_valid_host(url):
        return False
        
    parsed = urllib.parse.urlparse(url)
    # Valid tutorial lessons live under /cpp-tutorial/ 
    if not parsed.path.startswith("/cpp-tutorial/"):
        return False
        
    return True

def resolve_absolute_url(base_url: str, href: str) -> str:
    """
    Safely resolves a relative href against a given base URL.
    Returns a fully normalized absolute URL.
    """
    if not href:
        return ""
    joined = urllib.parse.urljoin(base_url, href)
    return normalize_url(joined)

def is_same_canonical_url(url1: str, url2: str) -> bool:
    """Checks if two URLs represent the same canonical destination."""
    return normalize_url(url1) == normalize_url(url2)
