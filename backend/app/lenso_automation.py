"""
Lenso.ai automation module using Patchright for image upload and search.
Handles the complete workflow from image upload to result extraction.
"""

import os
from pathlib import Path
from typing import Any

from app.browser_automation import BrowserAutomation
from app.core.log_config import logger


class LensoAutomation(BrowserAutomation):
    """Specialized browser automation for Lenso.ai image search."""
    
    def __init__(self, headless: bool = True, user_data_dir: str | None = None):
        """
        Initialize Lenso automation with browser automation.
        
        Args:
            headless: Whether to run browser in headless mode
            user_data_dir: Directory for persistent browser profile
        """
        super().__init__(headless=headless, user_data_dir=user_data_dir)
        self.base_url = "https://lenso.ai"
        
    async def upload_image_to_lenso(self, image_path: str, wait_time: int = 10) -> list[str]:
        """
        Upload an image to Lenso.ai and collect all result image URLs.
        
        Args:
            image_path: Path to the image file (JPG, PNG, WEBP; <10MB, >=200x200px)
            wait_time: Seconds to wait after upload for results
            
        Returns:
            List of image URLs from search results, or empty list if failed
        """
        try:
            # Validate image
            if not os.path.exists(image_path):
                raise FileNotFoundError(f"Image not found: {image_path}")
                
            file_size = os.path.getsize(image_path) / (1024 * 1024)  # MB
            if file_size > 10:
                raise ValueError(f"File too large: {file_size:.1f}MB (max 10MB)")
                
            logger.info(f"Starting Lenso.ai upload for: {os.path.basename(image_path)}")
            
            # Navigate to Lenso.ai
            await self.navigate_to(self.base_url)
            
            # Handle cookie consent
            await self.handle_cookie_consent()
            
            # Wait for upload area to load
            if not await self.wait_for_element("div.wrapper[data-v-009573f6]", timeout=10000):
                logger.error("Upload area not found")
                return []
                
            logger.info("Upload area loaded")
            
            # Method 1: Try to find hidden <input type="file"> (most reliable)
            upload_success = await self.upload_file_to_input(image_path, "input[type='file']")
            
            if not upload_success:
                # Method 2: Fallback to clicking the drag area to trigger input
                logger.info("No direct file input; clicking drag area...")
                await self.click_element("div.drag-area-icon, div.drag-area-title")
                await self.wait_for_timeout(1000)
                upload_success = await self.upload_file_to_input(image_path, "input[type='file']")
                
            if not upload_success:
                logger.error("Failed to upload image")
                return []
                
            logger.info(f"Image uploaded successfully: {os.path.basename(image_path)}")
            
            # Handle privacy consent modal
            await self.handle_privacy_consent()
            
            # Wait for search results
            logger.info("Waiting for search results...")
            await self.wait_for_timeout(wait_time * 1000)
            
            # Collect all image URLs from results
            image_urls = await self.collect_result_images()
            
            # Take screenshot for verification
            screenshot_path = Path("lenso_results.png")
            await self.take_screenshot(str(screenshot_path))
            
            logger.info(f"Collected {len(image_urls)} image URLs from Lenso.ai")
            return image_urls
            
        except Exception as e:
            logger.error(f"Error in Lenso.ai automation: {e}")
            await self.take_screenshot("lenso_error.png")
            return []
            
    async def handle_privacy_consent(self) -> None:
        """Handle the privacy consent modal that appears after upload."""
        try:
            logger.info("Waiting for consent modal...")
            
            # Wait for the consent modal container to appear
            if not await self.wait_for_element("div.manage-consents-modal", timeout=10000):
                logger.info("No consent modal found")
                return
                
            logger.info("Consent modal appeared")
            await self.wait_for_timeout(1000)  # Give modal time to fully render
            
            # Click privacy policy checkbox using JavaScript for reliability
            await self.execute_javascript(
                "document.getElementById('privacy-policy').click();"
            )
            logger.info("Clicked privacy policy checkbox")
            await self.wait_for_timeout(500)
            
            # Click facial search consent checkbox using JavaScript
            await self.execute_javascript(
                "document.getElementById('facial-search-consent').click();"
            )
            logger.info("Clicked facial search consent checkbox")
            await self.wait_for_timeout(1000)
            
            # Click the "Perform Search" button (wait for it to be enabled)
            if await self.wait_for_element("button.perfom-search-btn", timeout=10000):
                await self.execute_javascript(
                    "document.querySelector('button.perfom-search-btn').click();"
                )
                logger.info("Clicked 'Perform Search' button")
                
                # Note: Captcha handling would need manual intervention or a captcha service
                logger.warning("CAPTCHA may need to be solved manually")
                
                # Wait for potential captcha verification button
                await self.wait_for_timeout(3000)
                if await self.wait_for_element("button.verify-btn", timeout=5000):
                    await self.execute_javascript(
                        "document.querySelector('button.verify-btn').click();"
                    )
                    logger.info("Clicked verification button")
            else:
                logger.warning("Perform Search button not found")
                
        except Exception as e:
            logger.error(f"Error handling consent modal: {e}")
            await self.take_screenshot("consent_modal_error.png")
            
    async def collect_result_images(self) -> list[str]:
        """
        Collect all image URLs from the search results.
        
        Returns:
            List of image URLs from search results
        """
        try:
            # Wait a bit for results to load
            await self.wait_for_timeout(3000)
            
            # Find all images with class "result-image"
            image_urls = await self.get_all_element_attributes("img.result-image", "src")
            
            logger.info(f"Found {len(image_urls)} result images")
            
            if len(image_urls) == 0:
                logger.warning("No result images found!")
                await self.take_screenshot("no_results_error.png")
                
            # Log first few URLs for debugging
            for idx, url in enumerate(image_urls[:5], 1):
                logger.debug(f"  {idx}. {url[:80]}...")
                
            return image_urls
            
        except Exception as e:
            logger.error(f"Error collecting results: {e}")
            await self.take_screenshot("collection_error.png")
            return []
            
    async def get_search_results_info(self) -> dict[str, Any]:
        """
        Get additional information about the search results.
        
        Returns:
            Dictionary containing search results metadata
        """
        try:
            # Get page title
            title = await self.execute_javascript("() => document.title")
            
            # Get number of results (if available)
            results_count = None
            count_selectors = [
                ".results-count",
                ".search-results-count",
                "[data-results-count]"
            ]
            
            for selector in count_selectors:
                count_text = await self.get_element_text(selector)
                if count_text:
                    results_count = count_text
                    break
                    
            # Get any error messages
            error_message = await self.get_element_text(".error-message, .alert-error")
            
            return {
                "title": title,
                "results_count": results_count,
                "error_message": error_message,
                "current_url": self.page.url
            }
            
        except Exception as e:
            logger.error(f"Error getting search results info: {e}")
            return {}


async def upload_image_to_lenso(image_path: str, headless: bool = True, wait_time: int = 10) -> list[str]:
    """
    Convenience function to upload an image to Lenso.ai and collect results.
    
    Args:
        image_path: Path to the image file
        headless: Whether to run browser in headless mode
        wait_time: Seconds to wait after upload for results
        
    Returns:
        List of image URLs from search results
    """
    async with LensoAutomation(headless=headless) as automation:
        return await automation.upload_image_to_lenso(image_path, wait_time)